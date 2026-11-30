"""Render the example teaser in Node, without a browser, in both languages."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_teaser_renders_the_same_layout_in_both_languages_with_clean_wording():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node is optional outside browser-asset validation')
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([node, '-e', r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
function render(lang,file){
 const nodes={};const ctx={document:{documentElement:{lang},querySelector:s=>nodes[s]??={innerText:'',innerHTML:'',textContent:''}},Intl,Date};
 vm.createContext(ctx);
 vm.runInContext(fs.readFileSync('src/mamatch/web/teaser_demo/assets/app.js','utf8').replace(/initialise\(\);\s*$/,''),ctx);
 ctx.sample=JSON.parse(fs.readFileSync('src/mamatch/web/teaser_demo/data/'+file,'utf8'));
 vm.runInContext('renderTeaser(sample)',ctx);
 return nodes['#teaser-content'].innerHTML;
}
const en=render('en','teaser.json'),zh=render('zh-CN','teaser_zh.json');
assert.deepEqual(en.match(/<[^>]+>/g),zh.match(/<[^>]+>/g));
assert(!/[A-Za-z]/.test(zh.replace(/<[^>]+>/g,'')), 'Chinese teaser contains Latin letters');
assert(!/[一-鿿]/.test(en.replace(/<[^>]+>/g,'')), 'English teaser contains Chinese');
assert(en.includes('RMB 25–40 million') && en.includes('RMB 4–7 million'));
assert(en.includes('strategic buyers, industrial-services consolidators and experienced owner-operators.'));
assert(zh.includes('人民币2,500万元至4,000万元') && zh.includes('产业投资者、工业服务行业整合方及具备经营管理经验的收购方'));
assert(!/undefined|null|NaN/.test(en+zh));
console.log('teaser render ok');
'''], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
