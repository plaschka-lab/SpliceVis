// Enrich every dashboard CXC variant after current and historical assets are staged.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(process.argv[2] || '.');
const helper = fs.readFileSync(process.argv[3] || path.join(root, 'scripts/named_selection_browser.py'), 'utf8');
const {components} = require(path.join(root, 'web/comparison-export.js'));
const db = JSON.parse(fs.readFileSync(path.join(root, 'data/structures.json')));
const marker = '# Embedded named-selection specification for remote execution from GitHub.';
for (const record of db.records) {
  const groups = components(record, db.protein_lookup);
  for (const dir of ['scripts','scripts_systematic','scripts_with_primary_maps','scripts_systematic_with_primary_maps']) {
    const folder = path.join(root,dir), id = record.pdb_id;
    const cxcFile = path.join(folder,id+'.cxc');
    const specFile = path.join(folder,'selector_specs',id+'_selections.json');
    if (!fs.existsSync(specFile) || !fs.existsSync(cxcFile)) continue;
    const spec = JSON.parse(fs.readFileSync(specFile));
    let cxc = fs.readFileSync(cxcFile,'utf8').replace(/# Online component hierarchy\n[\s\S]*?# End online component hierarchy\n/g,'');
    const slots = cxc.match(/^svmodel begin (.+)$/m)?.[1].split(' ');
    const sourceCommands = slots ? cxc.replace(/^svmodel run (.*)$/gm, (_, command) =>
      command.replace(/\$(\d+)/g, (_, i) => slots[Number(i) - 1])) : cxc;
    const pages = new Map();
    for (const substrate of record.substrate_types || []) {
      for (const pair of substrate.pairwise_alignments || []) {
        if (pair.alignment_html) pages.set(pair.alignment_html, 'pre-mRNA · ' + (substrate.reference_label || substrate.type));
      }
    }
    for (const rna of record.snrna_alignments || []) {
      if (rna.alignment_html) pages.set(rna.alignment_html, rna.snrna);
    }
    delete spec.alignment_url;
    spec.alignments = Array.from(pages, ([file, label]) => {
      const url = new URL(file, 'https://plaschka-lab.github.io/SpliceVis/');
      url.searchParams.set('viewer', 'chimerax');
      if (dir.startsWith('scripts_systematic')) url.searchParams.set('chain_ids', 'systematic');
      return {label, url: url.href};
    });
    const rename = new Map();
    for (const m of sourceCommands.matchAll(/^changechains\s+#([\d.]+)\s+(\S+)\s+(\S+)/gm)) {
      if (m[1] !== spec.structure_model_id) continue;
      const from=m[2].split(','), to=m[3].split(',');
      const step=new Map(from.map((v,i)=>[v,to[i]]));
      for(const [old,current] of rename) if(step.has(current)) rename.set(old,step.get(current));
      for(const [a,b] of step) if(!rename.has(a)) rename.set(a,b);
    }
    if(record.rnas?.length) {
      const viewer=['Chaetomium thermophilum','C. reinhardtii','L. tarentolae'].includes(record.species)?'remaining-series':record.species==='C. elegans'?'elegans-series':record.species==='Human'?'human-series':['S. cerevisiae','S. pombe'].includes(record.species)?'yeast-series':'rna-network';
      const rnaIds=new Set(record.rnas.flatMap(r=>r.chains.split(';').map(k=>k.trim())));
      const chains=Object.fromEntries([...rename].filter(([a,b])=>a!==b && rnaIds.has(a)));
      spec.rna_2d={viewer,chains};
    } else delete spec.rna_2d;
    const parents = new Map(), rows=[], commands=[];
    for(const c of groups.filter(c=>c.kind==='protein'||c.wholeRna)) {
      const chains=[...new Set(c.queries.map(q=>rename.get(q.auth_asym_id)||q.auth_asym_id))];
      if (!chains.length) continue;
      if(chains.some(x=>!/^\w+$/.test(x))) throw Error('Unsupported chain in '+id+': '+chains);
      const group=c.wholeRna?c.label:c.proteinGroup;
      if(c.wholeRna) for(const chain of chains) parents.set(chain,group);
      const name='sv_'+id+'_'+c.id.replace(':','_');
      const atomspec='#'+spec.structure_model_id+'/'+chains.join(',');
      const rootSlot = slots ? slots.indexOf(String(spec.structure_group_id)) + 1 : 0;
      if (slots && !rootSlot) throw Error('Missing structure slot in ' + cxcFile);
      const target = slots ? atomspec.replace(/^#\d+/, () => '#$' + rootSlot) : atomspec;
      commands.push((slots ? 'svmodel run ' : '') + 'name ' + name + ' ' + target);
      rows.push({name,atomspec,label:c.wholeRna?'Whole '+c.label:c.label,color:c.color,group,family:c.wholeRna?'RNA':'Proteins',kind:'viewer_component'});
    }
    for(const row of spec.selectors.filter(s=>s.kind!=='viewer_component')) {
      if(row.kind==='rna_feature'){
        const chain=row.atomspec.match(/\/([^/:, ]+)/)?.[1];
        row.group=parents.get(chain)||'Other RNA features';
      }else row.family='Named groups';
      rows.push(row);
    }
    spec.selectors=rows;
    // Keep the original selectors for grouped labels and saved command workflows.
    const at=cxc.indexOf('# Searchable named selection browser.');
    if(at<0) throw Error('Missing browser in '+cxcFile);
    cxc=cxc.slice(0,at)+'# Online component hierarchy\n'+commands.join('\n')+'\n# End online component hierarchy\n'+cxc.slice(at);
    const browser=path.join(folder,'selection_browser_scripts',id+'_selection_browser.py');
    const old=fs.readFileSync(browser,'utf8');
    const start=old.indexOf('_EMBEDDED_SPEC = json.loads');
    if(start < 0) throw Error('Missing embedded browser entry point in '+browser);
    const tail=old.slice(start);
    const payload=JSON.stringify(JSON.stringify(spec)).replaceAll('\u2028','\\u2028').replaceAll('\u2029','\\u2029');
    fs.writeFileSync(browser,helper.split('\nif "session" in globals()')[0].trimEnd()+'\n\n'+marker+'\n_EMBEDDED_SPEC_JSON = '+payload+'\n'+tail);
    fs.writeFileSync(specFile,JSON.stringify(spec,null,2)+'\n');
    fs.writeFileSync(cxcFile,cxc);
    if(dir==='scripts_with_primary_maps' && id in db.primary_map_scripts) db.primary_map_scripts[id]=cxc;
    if(!fs.existsSync(path.join(folder,'named_selection_browser.py'))||fs.readFileSync(path.join(folder,'named_selection_browser.py'),'utf8')!==helper)fs.writeFileSync(path.join(folder,'named_selection_browser.py'),helper);
  }
}

fs.writeFileSync(path.join(root,'data/structures.json'),JSON.stringify(db,null,2)+'\n');

require('node:child_process').execFileSync('python3', [path.join(__dirname, 'compact_model_ids.py'), root], {stdio:'inherit'});
