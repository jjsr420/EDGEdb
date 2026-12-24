'use strict';
// Private host adapter. No installation, file writes, settings, telemetry or remote requests.
const http=require('node:http');
function query(port,operation,args){
  if(!Number.isInteger(port)||port<1||port>65535||!['inspect','repairs','usedBy'].includes(operation))
    throw new Error('Expected a local read operation');
  return new Promise((resolve,reject)=>{
    const req=http.get({hostname:'127.0.0.1',port,path:'/api/'+operation+'?'+new URLSearchParams(args),timeout:10000},res=>{
      const parts=[];let size=0;
      res.on('data',b=>{
        size+=b.length;
        if(size>8*1024*1024)res.destroy(new Error('Response too large'));
        else parts.push(b);
      });
      res.on('end',()=>{
        try{
          const obj=JSON.parse(Buffer.concat(parts));
          if(res.statusCode!==200||obj.catalog!==args.catalog||!obj.snapshot)throw Error(obj.error||'Unexpected snapshot');
          resolve(obj);
        }catch(e){reject(e);}
      });
      res.on('error',reject);
    });
    req.on('timeout',()=>req.destroy(new Error('Local service timed out')));
    req.on('error',reject);
  });
}
async function read(port,catalog,key){
  const [owner,uses]=await Promise.all(['inspect','usedBy'].map(operation=>query(port,operation,{catalog,key,limit:10})));
  if(owner.snapshot!==uses.snapshot||owner.key!==uses.key)throw Error('Resource changed between reads');
  return {owner,uses};
}
function activate(context,api=require('vscode')){
  context.subscriptions.push(api.commands.registerCommand('edgedb.inspectStock',async()=>{
    const catalog=await api.window.showQuickPick(['stock251','stock25'],{title:'EDGEdb · Stock build'});
    if(!catalog)return;
    const key=await api.window.showInputBox({prompt:'Depot path or ID'});
    if(!key)return;
    try{
      const {owner}=await read(8765,catalog,key);
      const content=typeof owner.report==='string'?owner.report:JSON.stringify(owner,null,2);
      const doc=await api.workspace.openTextDocument({content,language:'plaintext'});
      await api.window.showTextDocument(doc,{preview:true});
    }catch(e){await api.window.showErrorMessage('EDGEdb · '+e.message+'. Check the local explorer on port 8765.');}
  }));
}
module.exports={activate,read,query};
