// OSM-Bäche (Geofabrik-Auszug Österreich, Shapefile gis_osm_waterways_free_1) per HTTP-Range
// direkt aus dem 1,4-GB-Zip lesen und mit den Eisfällen verschneiden. Läuft im Browser auf
// https://download.geofabrik.de (gleiche Herkunft). Vorher: window.PTS = [[uid, lat, lon], ...]
// und window.GU / window.GENTS (Zip-URL und Zentralverzeichnis, siehe unten) setzen.
// Ergebnis JSON.stringify(ORES) -> daten/osm_nahbereich_roh.json

window.zipReadRange = async function(ent){ const h=new Uint8Array(await (await fetch(GU,{headers:{Range:'bytes='+ent.lo+'-'+(ent.lo+29)}})).arrayBuffer()); const dv=new DataView(h.buffer); const fl=dv.getUint16(26,true), xl=dv.getUint16(28,true); const s=ent.lo+30+fl+xl; const data=new Uint8Array(await (await fetch(GU,{headers:{Range:'bytes='+s+'-'+(s+ent.cs-1)}})).arrayBuffer()); if(ent.m===0) return data; return new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()); };
window.processOSM = async function(R, KEEP){
  const shp = await zipReadRange(GENTS.find(e=>e.name==='gis_osm_waterways_free_1.shp'));
  const dbf = await zipReadRange(GENTS.find(e=>e.name==='gis_osm_waterways_free_1.dbf'));
  const dv = new DataView(shp.buffer, shp.byteOffset, shp.byteLength);
  const C=0.01, grid=new Map();
  const P = PTS.map(([u,la,lo])=>({u,la,lo,kx:111320*Math.cos(la*Math.PI/180),ky:110574}));
  P.forEach((p,k)=>{ const key=Math.floor(p.lo/C)+','+Math.floor(p.la/C); if(!grid.has(key)) grid.set(key,[]); grid.get(key).push(k); });
  const best = P.map(()=>({d:1e9,rec:-1})), bestStream = P.map(()=>({d:1e9,rec:-1}));
  const kept = {};
  const hl=new DataView(dbf.buffer).getUint16(8,true), rl=new DataView(dbf.buffer).getUint16(10,true); const f=[]; for(let o=32;dbf[o]!==0x0D;o+=32) f.push([new TextDecoder().decode(dbf.subarray(o,o+11)).replace(/\0.*$/,''), dbf[o+16]]);
  const rec2=(r)=>{let o=hl+r*rl+1; const a={}; for(const [n,l] of f){ a[n]=new TextDecoder('utf-8').decode(dbf.subarray(o,o+l)).trim(); o+=l;} return a;};
  const fcIdx = (()=>{let o=1; for(const [n,l] of f){ if(n==='fclass') return [o,l]; o+=l;} })();
  const fclass = r => new TextDecoder().decode(dbf.subarray(hl+r*rl+fcIdx[0], hl+r*rl+fcIdx[0]+fcIdx[1])).trim();
  let off=100, rec=0;
  while (off < shp.length) {
    const clen = dv.getInt32(off+4,false)*2; const c=off+8;
    if (dv.getInt32(c,true)!==0) {
      const xmin=dv.getFloat64(c+4,true), ymin=dv.getFloat64(c+12,true), xmax=dv.getFloat64(c+20,true), ymax=dv.getFloat64(c+28,true);
      const cand=[];
      for (let gx=Math.floor((xmin-0.008)/C); gx<=Math.floor((xmax+0.008)/C); gx++) for (let gy=Math.floor((ymin-0.006)/C); gy<=Math.floor((ymax+0.006)/C); gy++) { const g=grid.get(gx+','+gy); if(g) cand.push(...g); }
      if (cand.length) {
        const isStream = ['stream','drain','ditch'].includes(fclass(rec));
        const np=dv.getInt32(c+36,true), npt=dv.getInt32(c+40,true);
        const parts=[]; for(let i=0;i<np;i++) parts.push(dv.getInt32(c+44+4*i,true)); parts.push(npt);
        const p0=c+44+4*np; const X=i=>dv.getFloat64(p0+16*i,true), Y=i=>dv.getFloat64(p0+16*i+8,true);
        for (let pi=0;pi<np;pi++){ let cur=null;
          for (let i=parts[pi];i<parts[pi+1]-1;i++){
            let near=false;
            for (const k of cand){ const p=P[k];
              const x1=(X(i)-p.lo)*p.kx, y1=(Y(i)-p.la)*p.ky, x2=(X(i+1)-p.lo)*p.kx, y2=(Y(i+1)-p.la)*p.ky;
              const dx=x2-x1, dy=y2-y1, L2=dx*dx+dy*dy; let t=L2>0?-(x1*dx+y1*dy)/L2:0; t=Math.max(0,Math.min(1,t));
              const d=Math.hypot(x1+t*dx, y1+t*dy);
              if (d<best[k].d) best[k]={d:Math.round(d*10)/10,rec};
              if (isStream && d<bestStream[k].d) bestStream[k]={d:Math.round(d*10)/10,rec};
              if (d<KEEP) near=true;
            }
            if (near){ if(!cur){cur=[[+X(i).toFixed(5),+Y(i).toFixed(5)]]; (kept[rec] ||= []).push(cur);} cur.push([+X(i+1).toFixed(5),+Y(i+1).toFixed(5)]); } else cur=null;
          }
        }
      }
    }
    off = c + clen; rec++;
  }
  const recs={}; for (const r of new Set([...Object.keys(kept).map(Number), ...best.map(b=>b.rec), ...bestStream.map(b=>b.rec)])) if(r>=0){ const a=rec2(r); recs[r]={osm_id:a.osm_id, fclass:a.fclass, name:a.name, width:a.width}; }
  return {nrec:rec, fields:f.map(x=>x[0]), best:P.map((p,k)=>[p.u, best[k].d, best[k].rec, bestStream[k].d, bestStream[k].rec]), recs, kept};
};
const t0=performance.now(); window.ORES = await processOSM(300, 500);
JSON.stringify({ms:Math.round(performance.now()-t0), nrec:ORES.nrec, fields:ORES.fields, kept:Object.keys(ORES.kept).length, lt25:ORES.best.filter(b=>b[1]<=25).length, lt75:ORES.best.filter(b=>b[1]<=75).length, size:JSON.stringify(ORES).length})
