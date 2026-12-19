// One connection per access token. The effect owns the lifetime, this store owns retries.
function createLabStream(set, Source) {
  let token, stream, timer, stable, lastId, failures = 0;
  const handlers = new Map();
  function closeStream() {
    clearTimeout(stable);
    const old = stream;
    stream = undefined;
    if (old) {
      old.onerror = old.onopen = null;
      old.close();
    }
  }
  function disconnect() {
    clearTimeout(timer);
    closeStream();
    token = lastId = undefined;
    failures = 0;
    set({eventSource:null, isConnected:false, isConnecting:false});
  }
  function failed(event) {
    closeStream();
    set({eventSource:null, isConnected:false, isConnecting:false});
    const status = Number(event?.status || 0);
    if (!token || (status >= 400 && status < 500 && ![408,429].includes(status)) || failures >= 5) return;
    const base = status === 429 ? 30000 : 1000 * (2 ** failures);
    failures++;
    timer = setTimeout(open, base + Math.floor(Math.random()*500));
  }
  function open() {
    if (!token || stream) return;
    set({isConnecting:true});
    const headers = {Authorization:'Bearer '+token};
    if (lastId) headers['Last-Event-ID'] = lastId;
    try {
      const source = stream = new Source('/api/sse', {headers, withCredentials:true, heartbeatTimeout:75000});
      handlers.forEach((handler, name) => source.addEventListener(name,handler));
      source.onopen = () => {
        if (source !== stream) return;
        clearTimeout(stable);
        stable = setTimeout(() => { if (source === stream) failures=0; },60000);
        set({eventSource:source, isConnected:true, isConnecting:false});
      };
      source.onerror = e => { if (source === stream) failed(e); };
    } catch (error) { failed(error); }
  }
  function unsubscribe(name) {
    if (handlers.has(name)) stream?.removeEventListener(name,handlers.get(name));
    handlers.delete(name);
  }
  return {
    eventSource:null, isConnected:false, isConnecting:false, subscriptions:handlers,
    connect(next) {
      if (!next || next === token) return;
      disconnect();
      token=next;
      open();
    },
    disconnect,
    subscribe(name,fn) {
      unsubscribe(name);
      const handler=e=>{
        if (e.lastEventId) lastId=e.lastEventId;
        try { fn(JSON.parse(e.data)); } catch { console.warn('Invalid stream event'); }
      };
      handlers.set(name,handler);
      stream?.addEventListener(name,handler);
    },
    unsubscribe
  };
}
