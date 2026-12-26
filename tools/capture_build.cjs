/* Synthetic deployment tutorial. Example values below are not measured benchmark data. */
const panes=[
  ['包构建中断','FAILED','依赖解析失败','registry resolve','504','920 ms','ERROR','npm run build','GET /registry/ui-widget/latest','HTTP 504 Gateway Timeout','ERR! ETIMEDOUT in resolver','exit code 1   •   build stopped'],
  ['回滚策略','READY','回退到稳定版本','release fallback','v1.5','2 replicas','READY','releases list','v1.6    pending verification','v1.5    stable','releases switch v1.5 --dry-run','Ready to restore v1.5'],
  ['压测报表','DONE','响应时间与吞吐量','load test','126 ms','840 req/s','P95','load --clients 12 --time 30s','requests / second      840','latency median          54 ms','latency p95            126 ms','status 2xx             100 %'],
  ['流水线操作','RUNNING','检查配置与执行步骤','configure / run','release','test + build','BRANCH','git switch release','pipeline check config.toml','2 stages: test → build','pipeline run --scope release','scheduled / job B-041'],
  ['单元测试','DONE','测试结果与覆盖率','unit suite','32 / 32','94 %','PASSED','npm run test','✓  parse-config    11 passed','✓  memory-cache    21 passed','32 tests passed, 0 failed','line coverage      94 %'],
  ['增量缓存','HIT','锁文件与依赖复用','cache layers','HIT','npm-cache','CACHE','cache inspect --key npm-cache','lockfile hash unchanged','dependency tree restored','skipped install step','ready for next run']
]
const captions=[
  ['程序报错分析 · 网关超时','先做程序报错分析。下载依赖时遇到网关超时，检查服务器连接和失败日志。'],
  ['版本回滚 · 选择稳定包','演练版本回滚。确认上一版可以使用，在切换服务之前，先预览恢复操作。'],
  ['压测数据 · 尾部延迟','再看压力测试的评测数据。这里给出了请求吞吐量和响应时间，重点查看长尾延迟。'],
  ['构建操作过程 · 执行任务','接着演示构建操作过程。切到发布分支，检查配置，再启动包含测试和打包的流水线。'],
  ['单元测试 · 结果展示','这里展示单元测试结果。全部用例都通过了，下一步检查代码覆盖率。'],
  ['构建加速 · 依赖缓存','最后查看依赖缓存。锁文件没有变化，直接复用上次下载的包，跳过安装步骤。']
]
const html = String.raw`<!doctype html><meta charset="utf-8">
<style>
*{box-sizing:border-box} body{margin:0;background:#0c1524;color:#e8f0fd;font:22px "Microsoft YaHei";padding:0 48px}
header,article,footer{display:flex;align-items:center;justify-content:space-between}
header{height:124px} header span{font:22px Consolas;letter-spacing:2px;color:#a1aec7}
header strong{font-size:31px} article{gap:28px;align-items:stretch}
main,aside{background:#111e32;border:1px solid #293d5b;border-radius:18px;overflow:hidden}
main{width:68%} aside{width:32%;padding:29px 33px;background:#172338}
nav{display:flex;align-items:center;gap:10px;background:#182841;border-bottom:1px solid #2e405e;padding:21px 28px;font:23px Consolas;color:#a5b6ce}
nav i{width:12px;height:12px;border-radius:10px;background:#8ba7ce}nav i:last-of-type{margin-right:14px}
pre{font:27px/1.88 Consolas,"Microsoft YaHei";height:277px;letter-spacing:0;padding:0 38px;color:#e8eef7}
b{color:var(--flag)}pre:after{content:'▍';color:var(--flag);animation: blink 1s steps(2) infinite}
@keyframes blink{to{opacity:0}}
small{font:bold 20px Consolas;color:#90a8c8;letter-spacing:2px}
#state{font:700 27px Consolas;color:var(--flag);margin:13px 0}
#stat{font:700 58px Consolas;letter-spacing:-1px;color:var(--flag);margin:14px 0}
#sub{font:31px Consolas}hr{border:none;border-top:1px solid #344966;margin:24px 0}
footer{margin-top:37px}footer div{padding:20px 0;border-top:4px solid #32435d;width:15%;color:#8098b9}
footer .active{border-color:var(--flag);color:white}footer span{font:18px Consolas;margin-right:14px}
</style>
<header><strong id="title"></strong><span>DEV / PIPELINE / SANDBOX</span></header>
<article><main><nav><i></i><i></i><i></i><span id="shell"></span></nav><pre></pre></main>
<aside><small>STATUS</small><div id="state"></div><hr><small id="key"></small><div id="stat"></div><div id="sub"></div></aside></article>
<footer></footer>
<script>
const panes=${JSON.stringify(panes)}
let anim
window.slide=key=>{
  clearInterval(anim)
  const i=Number(key),[topic,status,head,section,stat,sub,label,cmd,...output]=panes[i]
  document.documentElement.style.setProperty('--flag',i===0?'#ff9f8e':'#6ae8bd')
  document.getElementById('title').textContent=head
  document.getElementById('shell').textContent='ci-shell    /    '+section
  document.getElementById('state').textContent=status
  document.getElementById('key').textContent=label
  document.getElementById('stat').textContent=stat
  document.getElementById('sub').textContent=sub
  document.querySelector('footer').innerHTML=panes.map(([s],j)=>'<div class="'+(i===j?'active':'')+'"><span>0'+(j+1)+'</span>'+s+'</div>').join('')
  let n=0
  function draw(){
    document.querySelector('pre').innerHTML='<b> › '+cmd+'</b>\n'+output.slice(0,n).join('\n')
    if(n++>=output.length)clearInterval(anim)
  }
  draw()
  anim=setInterval(draw,1130)
}
</script>`
module.exports={
  name:'BuildLab', type:'合成演示   /   模拟数据',
  html, scenes:captions.map(([title,voice],i)=>[title,voice,[[0,'!'+i],[6.3,'?aside']]])
}
