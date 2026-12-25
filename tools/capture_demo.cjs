/* Local presenter capture. No network API, no profile reuse and no private desktop.
 * Usage (Windows, Node >=22, Chrome, FFmpeg, Microsoft Huihui Desktop):
 *   node tools/capture_demo.cjs tracewise
 *   node tools/capture_demo.cjs sciq
 *   node tools/capture_demo.cjs build
 * The editor only receives the resulting MP4, never these cues or narration.
 */
const fs = require('node:fs')
const path = require('node:path')
const {pathToFileURL} = require('node:url')
const {spawn, execFileSync} = require('node:child_process')
const {setTimeout: sleep} = require('node:timers/promises')
const root = path.resolve(__dirname, '..')
const input = process.argv[2]
if (!['tracewise','sciq','build'].includes(input)) throw Error('Expected tracewise | sciq | build')
const dest = process.argv[3] ? path.resolve(process.argv[3]) : path.join(root,'runs/clip-inputs')
fs.mkdirSync(dest,{recursive:true})
if(fs.existsSync(path.join(dest,input+'.mp4')))throw Error('Output exists. Pass a new directory as the last argument.')
const work = fs.mkdtempSync(path.join(dest,'capture-'+input+'-'))
const decks = {
  tracewise:{
    name:'TraceWise', type:'浏览器录屏   /   历史实验回放',
    page:'../aiops-rca-agent/docs/tracewise.html',
    scenes:[
      ['诊断工作台 · 操作过程','先看操作过程。切换左侧告警，点击服务拓扑，沿着依赖关系检查调用链。',[
        [0,'[data-page="desk"]'],[1.6,'[data-select="1"]'],[3.5,'[data-select="0"]'],
        [5.5,'.vertex:not(.focus)'],[7.8,'.vertex:last-of-type']]],
      ['上下文压缩 · 逐轮对照','这里是上下文压缩。切换到第三轮，实际输入缩短到五百六十七个词元。',[
        [0,'[data-context="2"]'],[1.4,'.tabs [data-context="0"]'],[3.4,'.tabs [data-context="1"]'],
        [5.0,'.tabs [data-context="2"]'],[7.8,'?pre:last-of-type']]],
      ['实验结果展示 · 三阶段对照','这是实验结果展示。基础模型答对十五例，监督微调后下降，强化学习后回到十三例。',[
        [0,'[data-close]'],[0,'[data-page="rl"]'],[2.0,'?tbody tr:first-child'],
        [4.8,'?tbody tr:nth-child(2)'],[7.0,'?tbody tr:nth-child(3)']]],
      ['模型训练 · 多轮工具采样','再看模型训练。每条轨迹记录了工具交互，采样一百三十二条，完成二十二次参数更新。',[
        [0,'#0'],[1.8,'#345'],[4,'#465'],[6.4,'#0'],[8,'?tbody tr:nth-child(3)']]],
      ['评测数据 · 策略消融','这是验证集的评测数据。四种策略各用了四十八次工具，比较命中情况和输入开销。',[
        [0,'[data-page="eval"]'],[1.7,'?tbody tr:first-child'],[3.3,'?tbody tr:nth-child(2)'],
        [5.2,'?tbody tr:nth-child(3)'],[7.0,'?tbody tr:nth-child(4)']]],
      ['程序报错分析 · 商品接口','最后看程序报错分析。商品接口返回五百错误。撤销故障以后，状态码恢复到了两百。',[
        [0,'[data-page="actions"]'],[4.7,'#95'],[7.0,'#0']]]
    ]
  }
}
const deck = decks[input] || require('./capture_'+input+'.cjs')
const run = (name,args) => execFileSync(name,args,{cwd:work,encoding:'utf8',windowsHide:true})
function narrate(){
  const lines=deck.scenes.map((s,i)=>"$v.SetOutputToWaveFile((Join-Path (Get-Location) '"+i+".wav'));$v.Speak('"+s[1].replaceAll("'","''")+"');$v.SetOutputToNull()")
  const script = ["$ProgressPreference='SilentlyContinue'","$ErrorActionPreference='Stop'","Add-Type -AssemblyName System.Speech",
    "$v = New-Object System.Speech.Synthesis.SpeechSynthesizer",
    "$v.SelectVoice('Microsoft Huihui Desktop')","$v.Rate=-1",...lines,"$v.Dispose()"].join('\n')
  run('powershell.exe',['-NoProfile','-NonInteractive','-EncodedCommand',Buffer.from(script,'utf16le').toString('base64')])
}
function encode(){
  const streams=[],filters=[]
  for (let i=0;i<deck.scenes.length;i++){
    streams.push('-i',i+'.wav')
    const seconds=Number(run('ffprobe',['-v','error','-show_entries','format=duration','-of','csv=p=0',i+'.wav']).trim())
    console.log('Speech duration',i,seconds)
    const pace=Math.max(0.90,seconds/8.95)
    filters.push('['+(i+1)+':a]aresample=48000,atempo='+pace.toFixed(5)+',adelay=330:all=1,apad,atrim=0:10[a'+i+']')
  }
  filters.push(deck.scenes.map((_,i)=>'[a'+i+']').join('')+'concat=n='+deck.scenes.length+':v=0:a=1[out]')
  run('ffmpeg',['-v','error','-y','-framerate','5','-i','%04d.jpg',...streams,
    '-filter_complex',filters.join(';'),'-map','0:v','-map','[out]','-vf','fps=25,format=yuv420p',
    '-c:v','libx264','-preset','veryfast','-threads','6','-crf','17','-c:a','aac','-b:a','160k',
    '-movflags','+faststart','-t',String(deck.scenes.length*10),'final.mp4'])
  fs.copyFileSync(path.join(work,'final.mp4'),path.join(dest,input+'.mp4'),fs.constants.COPYFILE_EXCL)
  console.log('Completed',path.join(dest,input+'.mp4'))
}
function overlay(name,type){
  const div=document.createElement('div')
  div.id='cd-caption'
  div.style.cssText='position:fixed;top:0;left:0;right:0;display:flex;align-items:center;z-index:2147483646;height:74px;background:#0a172a;color:white;font:600 21px "Microsoft YaHei";padding:0 35px;gap:24px;box-shadow:0 1px 0 #fff2'
  div.innerHTML='<span style="color:#64e3c3">'+name+'</span><span style="width:1px;height:34px;background:#ffffff38"></span><span id="cd-title" style="font-size:29px"></span><span style="margin-left:auto;font-size:16px;color:#b6c8df;letter-spacing:1px">'+type+'</span><span id="cd-bar" style="position:absolute;bottom:0;left:0;height:3px;background:#64e3c3"></span>'
  document.documentElement.appendChild(div)
  document.body.style.zoom='0.89'
  document.body.style.paddingTop='83px'
  document.documentElement.style.scrollBehavior='smooth'
  window.presenter=function(selector){
    if (selector.startsWith('#')) { window.scrollTo({top:Number(selector.slice(1)),behavior:'smooth'}); return true }
    if (selector.startsWith('$')) {
      const budget=document.getElementById('budget')
      budget.value=selector.slice(1)
      budget.dispatchEvent(new Event('input',{bubbles:true}))
      return true
    }
    if (selector.startsWith('!')) { window.slide(selector.slice(1)); return true }
    const focusOnly=selector.startsWith('?')
    const elem=document.querySelector(focusOnly?selector.slice(1):selector)
    if(!elem) return false
    const r=elem.getBoundingClientRect()
    const marker=document.createElement('span')
    marker.style.cssText='position:fixed;box-sizing:border-box;pointer-events:none;z-index:2147483645;box-shadow:0 0 0 3px #1585f4 inset;border-radius:9px;background:#117fec14;left:'+r.x+'px;top:'+r.y+'px;width:'+r.width+'px;height:'+r.height+'px'
    document.documentElement.appendChild(marker)
    marker.animate([{opacity:0.95},{opacity:1,offset:0.65},{opacity:0}],{duration:1450}).onfinish=()=>marker.remove()
    if (!focusOnly) elem.click()
    return true
  }
}
async function record(){
  const profile=path.join(work,'profile')
  const chrome=spawn(process.env.CHROME_EXE||'C:/Program Files/Google/Chrome/Application/chrome.exe',[
    '--headless=new','--disable-gpu','--disable-extensions','--no-first-run','--no-default-browser-check',
    '--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--disable-background-networking',
    '--user-data-dir='+profile,'about:blank'],{stdio:'ignore',windowsHide:true})
  try{
    const socketFile=path.join(profile,'DevToolsActivePort')
    for(let n=0;n<180 && !fs.existsSync(socketFile);n++) await sleep(60)
    const port=fs.readFileSync(socketFile,'utf8').split('\n')[0].trim()
    const pages=await (await fetch('http://127.0.0.1:'+port+'/json')).json()
    const ws=new WebSocket(pages.find(v=>v.type==='page').webSocketDebuggerUrl)
    await new Promise(done=>ws.onopen=done)
    const queue=new Map()
    let seq=0
    ws.onmessage=e=>{
      const m=JSON.parse(e.data)
      if(queue.has(m.id)){queue.get(m.id)(m);queue.delete(m.id)}
    }
    const send=async(method,params={})=>{
      const r=await new Promise(done=>{queue.set(++seq,done);ws.send(JSON.stringify({id:seq,method,params}))})
      if(r.error)throw Error(JSON.stringify(r.error))
      return r.result
    }
    async function js(expression){
      const a=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})
      if(a.exceptionDetails)throw Error(a.exceptionDetails.exception.description)
      return a.result.value
    }
    try{
      await send('Page.enable')
      await send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,mobile:false,deviceScaleFactor:1})
      const src=deck.page?path.resolve(root,deck.page):path.join(work,'simulation.html')
      if(deck.html)fs.writeFileSync(src,deck.html)
      if(!fs.existsSync(src))throw Error('Missing source '+src)
      await send('Page.navigate',{url:pathToFileURL(src).href})
      await sleep(600)
      await js('document.fonts.ready.then(()=>true)')
      await js('('+overlay+')('+JSON.stringify(deck.name)+','+JSON.stringify(deck.type)+')')
      const start=Date.now()
      for(const [i,[title,,events]] of deck.scenes.entries()){
        console.log(i,title)
        await js('document.getElementById("cd-title").textContent='+JSON.stringify(title))
        for(let tick=0;tick<50;tick++){
          const frame=i*50+tick
          await sleep(Math.max(0,start+frame*200-Date.now()))
          for(const [time,selector] of events){
            if(Math.round(time*5)===tick && !(await js('window.presenter('+JSON.stringify(selector)+')')))
              console.warn('Unmatched selector', selector)
          }
          await js('document.getElementById("cd-bar").style.width="'+(tick+1)*2+'%"')
          const r=await send('Page.captureScreenshot',{format:'jpeg',quality:96})
          fs.writeFileSync(path.join(work,String(frame).padStart(4,'0')+'.jpg'),Buffer.from(r.data,'base64'))
        }
      }
    } finally {
      ws.send(JSON.stringify({id:++seq,method:'Browser.close'}))
      ws.close()
    }
  } catch(err){chrome.kill();throw err}
}
async function main(){
  console.log(work)
  narrate()
  await record()
  encode()
  if(path.dirname(work)===dest && path.basename(work).startsWith('capture-'+input+'-'))
    fs.rmSync(work,{recursive:true,maxRetries:3})
}
main().catch(err=>{console.error(err);process.exitCode=1})
