'use strict';
// No dependency install required; targets the nine public Lambert Group pages.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict'), vm=require('node:vm');
const root=path.resolve(__dirname,'..');
const pages=['index.html','services.html','about.html','experience.html','insights.html','insight-ai-pilot.html','insight-project-health.html','contact.html','cv/index.html'];
const origin='https://www.lambertgroup.net';
const titles=new Set(), descriptions=new Set(), canonicals=new Set();
let refs=0, fragments=0;
function reference(from, ref) {
  ref=ref.replaceAll('&amp;','&'); if(/^(?:https?:|mailto:|tel:|\/\/)/i.test(ref))return;
  const [address,frag]=ref.split('#'); const relative=address.split('?')[0];
  let p=relative?path.resolve(path.dirname(from),decodeURIComponent(relative)):from;
  assert(p.startsWith(root+path.sep), 'Reference escapes site: '+ref);
  if(fs.existsSync(p)&&fs.statSync(p).isDirectory())p=path.join(p,'index.html');
  assert(fs.existsSync(p)&&fs.statSync(p).isFile(), 'Missing reference '+ref+' in '+from);
  refs++;
  if(frag&&p.endsWith('.html')){assert(fs.readFileSync(p,'utf8').includes('id="'+decodeURIComponent(frag)+'"'),'Missing anchor: '+ref);fragments++;}
}
for(const page of pages){
  const f=path.join(root,page), h=fs.readFileSync(f,'utf8');
  const footer=h.match(/<footer>[\s\S]*?<\/footer>/)?.[0]||''; assert(footer.includes('<a href="'+(page==='cv/index.html'?'../':'')+'contact.html">Contact Us</a>'),'Missing Contact Us footer '+page);
  const t=h.match(/<title>(.*?)<\/title>/s)?.[1], d=h.match(/<meta name="description" content="([^"]+)"/)?.[1], c=h.match(/<link rel="canonical" href="([^"]+)"/)?.[1];
  assert(t&&!titles.has(t),'Missing/duplicate title '+page); titles.add(t);
  assert(d&&!descriptions.has(d),'Missing/duplicate description '+page); descriptions.add(d);
  const expected=origin+(page==='index.html'?'/':page==='cv/index.html'?'/cv/':'/'+page);
  assert.equal(c,expected); canonicals.add(c);
  assert.equal((h.match(/<h1(?:\s|>)/gi)||[]).length,1,'h1 '+page);
  assert.match(h,/<html lang="en-CA"/);
  assert.match(h,/<meta name="viewport"/);
  assert.match(h,/<meta name="robots" content="index,follow"/);
  assert.doesNotMatch(h,/<div class="preview"|PRIVATE PREVIEW|Not for publication|business inquiry channel is not connected/i);
  assert(!h.includes('\uFFFD'),'Unicode replacement marker '+page);
  for(const m of h.matchAll(/\b(?:href|src)="([^"]+)"/gi))reference(f,m[1]);
  const ids=Array.from(h.matchAll(/\bid="([^"]+)"/gi),m=>m[1]); assert.equal(ids.length,new Set(ids).size,'Duplicate IDs '+page);
  for(const m of h.matchAll(/<img\b[^>]*>/gi))assert.match(m[0],/\balt="/i);
  for(const m of h.matchAll(/<label\b[^>]*\bfor="([^"]+)"/gi))assert(ids.includes(m[1]),'Missing label '+m[1]);
  for(const m of h.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g))JSON.parse(m[1]);
}
const css=path.join(root,'styles.css');
for(const m of fs.readFileSync(css,'utf8').matchAll(/url\(\s*["']?([^\s"')]+)["']?\s*\)/gi))reference(css,m[1]);
const sitemap=fs.readFileSync(path.join(root,'sitemap.xml'),'utf8');
assert.deepEqual(new Set(Array.from(sitemap.matchAll(/<loc>([^<]+)<\/loc>/g),m=>m[1])),canonicals);
assert.match(fs.readFileSync(path.join(root,'robots.txt'),'utf8'),/Sitemap: https:\/\/www\.lambertgroup\.net\/sitemap\.xml/);
assert.match(fs.readFileSync(path.join(root,'about.html'),'utf8'),/href="cv\/index.html"/);
const cv=fs.readFileSync(path.join(root,'cv/index.html'),'utf8');
assert.match(cv,/Senior IT Project Manager/);assert.match(cv,/2025 \(completed contract\)/);assert.doesNotMatch(cv,/Apr 2025\s*(?:[-\u2013\u2014]|&(?:ndash|mdash);|&#(?:8211|8212);)\s*Present|CDA-AMC|Canada.s Drug Agency/i);
const contact=fs.readFileSync(path.join(root,'contact.html'),'utf8');assert.match(contact,/mailto:randy@lambertgroup.net/);assert.match(contact,/<a class="btn small" href="tel:\+16474991410">Call 647 499 1410<\/a>/);
const buttons={}, opts=[{value:'',textContent:'Select'},{value:'ai',textContent:'AI Implementation & Enablement'}];
const fields={service:{value:'',options:opts,get selectedOptions(){return [opts.find(o=>o.value===this.value)];}},timing:{value:'Within 30 days'},challenge:{value:'',focus(){this.focused=true;}},result:{hidden:true,textContent:''},copy:{hidden:true},email:{hidden:true,href:''},status:{textContent:''},brief:{}};
for(const [id,el] of Object.entries(fields))el.addEventListener=(event,cb)=>buttons[id+':'+event]=cb;
let clip;
vm.runInNewContext(fs.readFileSync(path.join(root,'contact.js'),'utf8'),{document:{getElementById:id=>fields[id]},location:{search:'?service=ai'},URLSearchParams,encodeURIComponent,navigator:{clipboard:{async writeText(v){clip=v;}}}});
assert.equal(fields.service.value,'ai');
let prevented=false;buttons['brief:submit']({preventDefault(){prevented=true}});assert(prevented&&fields.challenge.focused&&fields.result.hidden);
fields.challenge.value='  A&B delivery?  ';buttons['brief:submit']({preventDefault(){}});
assert(!fields.email.hidden&&!fields.result.hidden&&!fields.copy.hidden);assert.match(fields.result.textContent,/A&B delivery\?/);
assert.match(fields.email.href,/^mailto:randy@lambertgroup\.net\?subject=/);
assert.equal(decodeURIComponent(fields.email.href.split('&body=')[1]),fields.result.textContent);
(async()=>{await buttons['copy:click']();assert.equal(clip,fields.result.textContent);console.log('PASS: '+pages.length+' pages, '+refs+' local references, '+fragments+' fragments, unique metadata, sitemap, CV, local brief and mailto draft. Manual browser and actual delivery remain separate.');})().catch(e=>{console.error(e);process.exitCode=1;});
