// Reassemble the ordered source sections without altering their bytes.
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const root=__dirname, dir=path.join(root,'sections');
const files=fs.readdirSync(dir).filter(f=>f.endsWith('.part')).sort();
if(files.length!==11) throw Error('Expected 11 sections');
const source=Buffer.concat(files.map(f=>fs.readFileSync(path.join(dir,f))));
const target=path.join(root,'submission','bot.py');
fs.writeFileSync(target,source);
console.log(crypto.createHash('sha256').update(source).digest('hex'));
