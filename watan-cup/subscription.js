const fs=require('fs'),crypto=require('crypto');
const file=process.env.SUBSCRIPTION_FILE||'/var/data/subscriptions.json';
const attempts=new Map();
let db={users:Object.create(null),tokens:Object.create(null)};try{const raw=JSON.parse(fs.readFileSync(file));db={users:Object.assign(Object.create(null),raw.users),tokens:Object.assign(Object.create(null),raw.tokens)}}catch(e){if(e.code!=='ENOENT')throw e}
function save(){fs.mkdirSync(require('path').dirname(file),{recursive:true});const t=file+'.tmp';fs.writeFileSync(t,JSON.stringify(db),{mode:0o600});fs.renameSync(t,file)}
function hash(p,s){return crypto.scryptSync(p,s,64).toString('hex')}
function active(u){return !!u&&!u.blocked&&u.until>Date.now()}
function user(req){return db.users[db.tokens[req.headers.authorization?.replace(/^Bearer /,'')]]}
function send(res,status,data){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(data))}
function admin(req){const a=Buffer.from(req.headers['x-admin-key']||''),b=Buffer.from(process.env.ADMIN_KEY||'');return b.length>=24&&a.length===b.length&&crypto.timingSafeEqual(a,b)}
function body(req){return new Promise((ok,no)=>{let s='';req.on('data',d=>{s+=d;if(s.length>10000)req.destroy()});req.on('end',()=>{try{ok(JSON.parse(s||'{}'))}catch{no()}});req.on('error',no)})}
function limited(req){const ip=req.socket.remoteAddress||'unknown',now=Date.now();const a=(attempts.get(ip)||[]).filter(t=>now-t<600000);a.push(now);attempts.set(ip,a);return a.length>20}
function pub(u){return {id:u.id,until:u.until,blocked:!!u.blocked,active:active(u),trialUsed:u.trialUsed}}
async function api(req,res){try{const d=req.method==='POST'?await body(req):{};if(req.url==='/api/auth'&&req.method==='POST'){if(limited(req))return send(res,429,{error:'محاولات كثيرة، حاول لاحقاً'});const id=String(d.id||'').trim().toLowerCase(),pass=String(d.password||'');if(!/^[a-z0-9_]{3,32}$/.test(id)||pass.length<8)return send(res,400,{error:'استخدم حساباً إنجليزياً وكلمة مرور 8 أحرف على الأقل'});let u=db.users[id];if(!u){if(d.login)return send(res,401,{error:'الحساب غير موجود'});const salt=crypto.randomBytes(16).toString('hex');u=db.users[id]={id,salt,hash:hash(pass,salt),until:Date.now()+3600000,trialUsed:true,blocked:false}}else if(!d.login||hash(pass,u.salt)!==u.hash)return send(res,401,{error:'الحساب موجود أو كلمة المرور غير صحيحة'});const token=crypto.randomBytes(32).toString('hex');db.tokens[token]=id;save();return send(res,200,{token,...pub(u)})}
if(req.url==='/api/status')return send(res,200,{active:active(user(req)),...(user(req)?pub(user(req)):{})});
if(req.url==='/api/admin'){if(!admin(req))return send(res,403,{error:'غير مصرح'});return send(res,200,Object.values(db.users).map(pub))}
if(req.url==='/api/admin/action'&&req.method==='POST'){if(!admin(req))return send(res,403,{error:'غير مصرح'});const u=db.users[d.id];if(!u)return send(res,404,{error:'الحساب غير موجود'});if(d.action==='renew')u.until=Math.max(Date.now(),u.until)+30*86400000;else if(d.action==='days'&&Number.isInteger(d.days)&&d.days>=1&&d.days<=365)u.until=Math.max(Date.now(),u.until)+d.days*86400000;else if(d.action==='block')u.blocked=true;else if(d.action==='enable')u.blocked=false;else if(d.action==='stop')u.until=0;else return send(res,400,{error:'إجراء غير صالح'});save();return send(res,200,pub(u))}return send(res,404,{error:'غير موجود'})}catch(e){console.error(e);return send(res,400,{error:'تعذر تنفيذ الطلب'})}}
module.exports={api,active,user};
