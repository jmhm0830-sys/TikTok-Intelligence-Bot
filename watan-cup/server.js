const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const {WebSocketServer,WebSocket}=require('ws');
const {WebcastPushConnection}=require('tiktok-live-connector');
const sub=require('./subscription');
const page=fs.readFileSync(path.join(__dirname,'index.html'));
const server=http.createServer((req,res)=>{if(req.url.startsWith('/api/'))return sub.api(req,res);res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});res.end(page)});
const wss=new WebSocketServer({server,path:'/live'}),sessions=new Map();
function send(c,data){if(c.readyState===WebSocket.OPEN)c.send(JSON.stringify(data))}
function publish(s,data){for(const [c,u] of s.clients)if(sub.active(u))send(c,data)}
function dispose(s){clearTimeout(s.timer);s.stopped=true;if(s.live)Promise.resolve(s.live.disconnect()).catch(()=>{});sessions.delete(s.name)}
function connect(s){if(s.stopped||!s.clients.size)return;const live=new WebcastPushConnection(s.name,{enableExtendedGiftInfo:true});s.live=live;live.connect().then(()=>{if(s.stopped){live.disconnect();return}publish(s,{type:'bridge-status',connected:true})}).catch(e=>{publish(s,{type:'bridge-status',connected:false,message:'تعذر الاتصال ببث TikTok؛ جاري إعادة المحاولة'});if(!s.stopped)s.timer=setTimeout(()=>connect(s),15000)});
live.on('gift',g=>{if(g.giftType===1&&!g.repeatEnd)return;publish(s,{eventId:String(g.msgId||`${g.uniqueId}-${g.giftId}-${Date.now()}`),user:g.nickname||g.uniqueId,avatar:g.profilePictureUrl,giftName:g.giftName,repeatCount:g.repeatCount||1,diamondCount:g.diamondCount||1})});
live.on('chat',g=>publish(s,{user:g.nickname||g.uniqueId,avatar:g.profilePictureUrl,comment:g.comment}));live.on('disconnected',()=>{if(!s.stopped){clearTimeout(s.timer);publish(s,{type:'bridge-status',connected:false});s.timer=setTimeout(()=>connect(s),15000)}});live.on('error',()=>{});}
wss.on('connection',(c,req)=>{const q=new URL(req.url,'http://localhost').searchParams,u=sub.user({headers:{authorization:'Bearer '+q.get('token')}}),name=(q.get('username')||'').trim().replace(/^@/,'').toLowerCase();if(!sub.active(u)||!/^[a-z0-9._]{2,24}$/.test(name)){c.close(1008,'Invalid account or username');return}let s=sessions.get(name);if(!s){s={name,clients:new Map(),stopped:false};sessions.set(name,s)}s.clients.set(c,u);c.on('close',()=>{s.clients.delete(c);if(!s.clients.size)dispose(s)});if(!s.live)connect(s);else send(c,{type:'bridge-status',connected:!!s.live.isConnected});});
setInterval(()=>{for(const s of sessions.values())for(const [c,u] of s.clients)if(!sub.active(u))c.close(1008,'Subscription expired')},5000);
server.listen(process.env.PORT||8080);
