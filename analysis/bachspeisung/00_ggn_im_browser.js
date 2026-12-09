// Verschneidung Gesamtgewässernetz (GGN v19, BMLUK) mit den Eisfall-Koordinaten.
// Läuft im Browser auf https://docs.umweltbundesamt.at (gleiche Herkunft wie der Download,
// daher kein CORS-Problem). Aus dem Cloud-Container ist der Server nicht erreichbar.
//
// Ablauf:
//   1. python 01_punkte_projizieren.py  -> daten/punkte_31287.json
//   2. Inhalt von daten/punkte_31287.json als window.PTSP = [...] in die Konsole kopieren
//   3. dieses Skript einfügen, Ergebnis JSON.stringify(RES) speichern als
//      daten/ggn_v19_nahbereich_roh.json
//
// Daten: "Gesamtgewässernetz - Fliessgewässer (Routen)", v19 WRG-Gewässer,
// https://docs.umweltbundesamt.at/s/8gyEkdH7KBAbnMr (Routen_v19.zip, EPSG:31287, CC BY 4.0)
// Für die Lage in/außerhalb Österreichs: "Flussgebietseinheiten, Österreich",
// https://docs.umweltbundesamt.at/s/EMFH3Acz6dqgKn9
//
// Keine fremden Bibliotheken: ZIP wird per DecompressionStream('deflate-raw') entpackt,
// Shapefile/DBF werden direkt gelesen.

window.zipEntries = function(buf){ const dv=new DataView(buf.buffer,buf.byteOffset,buf.byteLength); let e=buf.length-22; while(dv.getUint32(e,true)!==0x06054b50) e--; const n=dv.getUint16(e+10,true); let off=dv.getUint32(e+16,true); const out=[]; for(let i=0;i<n;i++){ const m=dv.getUint16(off+10,true), cs=dv.getUint32(off+20,true), us=dv.getUint32(off+24,true), fl=dv.getUint16(off+28,true), xl=dv.getUint16(off+30,true), cl=dv.getUint16(off+32,true), lo=dv.getUint32(off+42,true); const name=new TextDecoder().decode(buf.subarray(off+46,off+46+fl)); out.push({name,m,cs,us,lo}); off+=46+fl+xl+cl;} return out; };
window.zipRead = async function(buf,ent){ const dv=new DataView(buf.buffer,buf.byteOffset,buf.byteLength); const lo=ent.lo; const fl=dv.getUint16(lo+26,true), xl=dv.getUint16(lo+28,true); const data=buf.subarray(lo+30+fl+xl, lo+30+fl+xl+ent.cs); if(ent.m===0) return data; const ds=new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')); return new Uint8Array(await new Response(ds).arrayBuffer()); };

// processShp(buf, ents, dbf, R, KEEP): für jeden Punkt nächste GGN-Linie (Distanz m,
// Datensatz, Richtung des Liniensegments), Attribute der Linien im Umkreis und
// Linienstücke innerhalb KEEP m (für die Karte).
window.processShp = async function(buf, ents, dbf, R, KEEP){
  const shp = await zipRead(buf, ents.find(e=>e.name.endsWith('.shp')));
  const dv = new DataView(shp.buffer, shp.byteOffset, shp.byteLength);
  // grid of points, cell 1000 m
  const C=1000, grid=new Map();
  for (let k=0;k<PTSP.length;k++){ const [u,x,y]=PTSP[k]; const key=Math.floor(x/C)+','+Math.floor(y/C); if(!grid.has(key)) grid.set(key,[]); grid.get(key).push(k); }
  const best = PTSP.map(()=>({d:1e9,rec:-1,ax:null}));
  const near3k = PTSP.map(()=>false);
  const kept = {}; // rec -> list of parts (projected coords)
  let off=100, rec=0;
  while (off < shp.length) {
    const clen = dv.getInt32(off+4,false)*2; const c=off+8;
    const st = dv.getInt32(c,true);
    if (st!==0) {
      const xmin=dv.getFloat64(c+4,true), ymin=dv.getFloat64(c+12,true), xmax=dv.getFloat64(c+20,true), ymax=dv.getFloat64(c+28,true);
      // candidate points (within 3000 m of bbox)
      const cand=[];
      for (let gx=Math.floor((xmin-3000)/C); gx<=Math.floor((xmax+3000)/C); gx++) for (let gy=Math.floor((ymin-3000)/C); gy<=Math.floor((ymax+3000)/C); gy++) { const g=grid.get(gx+','+gy); if(g) cand.push(...g); }
      if (cand.length) {
        const np=dv.getInt32(c+36,true), npt=dv.getInt32(c+40,true);
        const parts=[]; for(let i=0;i<np;i++) parts.push(dv.getInt32(c+44+4*i,true)); parts.push(npt);
        const p0=c+44+4*np;
        const X=i=>dv.getFloat64(p0+16*i,true), Y=i=>dv.getFloat64(p0+16*i+8,true);
        for (let pi=0;pi<np;pi++){
          const a=parts[pi], b=parts[pi+1];
          let keepSeg=[], cur=null;
          for (let i=a;i<b-1;i++){
            const x1=X(i),y1=Y(i),x2=X(i+1),y2=Y(i+1);
            const dx=x2-x1, dy=y2-y1, L2=dx*dx+dy*dy;
            let segNear=false;
            for (const k of cand){
              const px=PTSP[k][1], py=PTSP[k][2];
              let t = L2>0 ? ((px-x1)*dx+(py-y1)*dy)/L2 : 0; t=Math.max(0,Math.min(1,t));
              const qx=x1+t*dx-px, qy=y1+t*dy-py; const d=Math.sqrt(qx*qx+qy*qy);
              if (d<3000) near3k[k]=true;
              if (d<best[k].d) best[k]={d:Math.round(d*10)/10, rec, ax:Math.round(Math.atan2(dx,dy)*180/Math.PI)};
              if (d<KEEP) segNear=true;
            }
            if (segNear){ if(!cur){cur=[[Math.round(x1),Math.round(y1)]]; keepSeg.push(cur);} cur.push([Math.round(x2),Math.round(y2)]); } else cur=null;
          }
          if (keepSeg.length){ (kept[rec] ||= []).push(...keepSeg); }
        }
      }
    }
    off = c + clen; rec++;
  }
  const recs = {};
  const used = new Set([...Object.keys(kept).map(Number), ...best.filter(b=>b.d<R).map(b=>b.rec)]);
  const dvh=new DataView(dbf.buffer, dbf.byteOffset, dbf.byteLength); const hl=dvh.getUint16(8,true), rl=dvh.getUint16(10,true); const f=[]; for(let o=32;dbf[o]!==0x0D;o+=32) f.push([new TextDecoder().decode(dbf.subarray(o,o+11)).replace(/\0.*$/,''), dbf[o+16]]);
  for (const r of used){ if(r<0) continue; let o=hl+r*rl+1; const a={}; for(const [n,l] of f){ a[n]=new TextDecoder('utf-8').decode(dbf.subarray(o,o+l)).trim(); o+=l;} recs[r]={NAME:a.NAME,GEW_KAT:a.GEW_KAT,KURZRID:a.KURZRID,HAUPTNEBEN:a.HAUPTNEBEN}; }
  return {nrec:rec, best: PTSP.map((p,k)=>[p[0], best[k].d, best[k].rec, best[k].ax, near3k[k]?1:0]), recs, kept};
};

const ZIPBUF = new Uint8Array(await (await fetch('/s/8gyEkdH7KBAbnMr/download')).arrayBuffer());
const ENTS = zipEntries(ZIPBUF);
const DBF = await zipRead(ZIPBUF, ENTS.find(e=>e.name.endsWith('.dbf')));
window.RES = await processShp(ZIPBUF, ENTS, DBF, 300, 500);

// Punkte außerhalb Österreichs (Punkt-in-Polygon gegen die Flussgebietseinheiten)
{
  const b=new Uint8Array(await (await fetch('/s/EMFH3Acz6dqgKn9/download')).arrayBuffer()); const e=zipEntries(b); const shp=await zipRead(b,e.find(x=>x.name.endsWith('.shp'))); const dv=new DataView(shp.buffer,shp.byteOffset,shp.byteLength);
  const rings=[]; let off=100; while(off<shp.length){const cl=dv.getInt32(off+4,false)*2,c=off+8; if(dv.getInt32(c,true)!==0){const np=dv.getInt32(c+36,true),npt=dv.getInt32(c+40,true); const parts=[];for(let i=0;i<np;i++)parts.push(dv.getInt32(c+44+4*i,true));parts.push(npt);const p0=c+44+4*np; for(let pi=0;pi<np;pi++){const r=[];for(let i=parts[pi];i<parts[pi+1];i++)r.push([dv.getFloat64(p0+16*i,true),dv.getFloat64(p0+16*i+8,true)]);rings.push(r);}} off=c+cl;}
  const inside=(x,y)=>{let n=0; for(const r of rings){for(let i=0,j=r.length-1;i<r.length;j=i++){const [xi,yi]=r[i],[xj,yj]=r[j]; if(((yi>y)!=(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi)) n++;}} return n%2===1;};
  window.AUSSERHALB = PTSP.filter(p=>!inside(p[1],p[2])).map(p=>p[0]).join(',');  // -> daten/uids_ausserhalb_at.txt
}
