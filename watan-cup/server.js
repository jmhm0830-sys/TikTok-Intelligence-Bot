const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const {WebSocketServer}=require('ws');
const sub=require('./subscription');
const page=fs.readFileSync(path.join(__dirname,'index.html'));
const server=http.createServer((req,res)=>{if(req.url.startsWith('/api/'))return sub.api(req,res);res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});res.end(page)});
const wss=new WebSocketServer({server,path:'/live'});
wss.on('connection',c=>{c.send(JSON.stringify({type:'bridge-status',connected:false,message:'ربط TikTok متوقف مؤقتاً'}));c.close(1000,'TikTok integration disabled');});
server.listen(process.env.PORT||8080);
