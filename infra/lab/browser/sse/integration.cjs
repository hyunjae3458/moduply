const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const html=fs.readFileSync('public/index.html','utf8');
const js=fs.readFileSync('public'+html.match(/src="([^"]+\.js)"/)[1],'utf8');
const code='var Do={exports:{}};'+js.slice(js.indexOf('var lN=Do.exports,Gy;'),js.indexOf('const r5=cn('))+';createLabStream(set,Xy.EventSourcePolyfill)';
async function run(){
  let requests=0,events=0,mode=404,writer;
  const state={};
  const api=vm.runInNewContext(code,{
    console:{log(){},warn(){},error(){}},setTimeout,clearTimeout,TextEncoder,TextDecoder,Response,AbortController,
    set:o=>Object.assign(state,o),
    fetch:async (url,opts)=>{
      requests++;
      assert(url.startsWith('/api/sse'));
      assert.equal(opts.headers.Authorization,'Bearer lab'+mode);
      if(mode===404)return new Response('Not found',{status:404});
      const stream=new ReadableStream({start(c){writer=c;c.enqueue(new TextEncoder().encode('event:connect\ndata:connected\n\nevent:notifications\ndata:{"id":1}\n\n'))}});
      return new Response(stream,{status:200,headers:{'Content-Type':'text/event-stream'}});
    }
  });
  api.connect('lab404');
  await wait(1450);
  assert.equal(requests,1);assert.equal(state.isConnected,false);assert.equal(state.isConnecting,false);
  console.log('PASS bundled polyfill: HTTP 404 -> one request');
  mode=200;
  api.subscribe('notifications',msg=>{if(msg.id===1)events++});
  api.connect('lab200');await wait(80);
  assert.equal(state.isConnected,true);assert.equal(events,1);
  writer.close();await wait(1900);
  assert.equal(requests,3);assert.equal(events,2);
  api.disconnect();await wait(100);
  assert.equal(state.isConnected,false);
  console.log('PASS bundled polyfill: HTTP 200 -> event -> EOF -> one retry -> event -> logout');
}
run().catch(e=>{console.error(e);process.exit(1)});
