/**
 * 将 TikZ 源码批量渲染为 SVG。
 * 用法：node backend/scripts/render_tikz.js jobs.json
 * jobs.json: [{ "id": "2024-北京-17", "out": "...svg", "source": "\\usetikzlibrary{...}\\begin{tikzpicture}..." }]
 */
const fs = require('fs')
const path = require('path')
const { createRequire } = require('module')

const req = createRequire(path.resolve(__dirname, '../../tools/tikz/package.json'))
const tex2svg = req('node-tikzjax').default

// 图形中的文字用 Computer Modern 字体绘制（cmmi10/cmsy10 等）。
// 生成的 SVG 独立打开时浏览器没有这些字体，符号会退化成乱码（如负号显示成 ¡），
// 因此把用到的字体以内嵌 base64 的形式写进 SVG，使其自包含。
const BAKOMA_DIR = path.resolve(
  __dirname,
  '../../tools/tikz/node_modules/node-tikzjax/css/bakoma/ttf',
)
const fontCache = new Map()

function fontFace(family) {
  if (fontCache.has(family)) return fontCache.get(family)
  let rule = ''
  const file = path.join(BAKOMA_DIR, `${family}.ttf`)
  if (fs.existsSync(file)) {
    const base64 = fs.readFileSync(file).toString('base64')
    rule =
      `@font-face{font-family:'${family}';` +
      `src:url(data:font/ttf;base64,${base64}) format('truetype')}`
  }
  fontCache.set(family, rule)
  return rule
}

function embedFonts(svg) {
  const families = [...new Set(svg.match(/font-family="([^"]*)"/g) || [])].map((m) =>
    m.slice('font-family="'.length, -1),
  )
  const rules = families.map(fontFace).filter(Boolean).join('')
  if (!rules) return svg
  const open = svg.indexOf('>', svg.indexOf('<svg'))
  if (open < 0) return svg
  return `${svg.slice(0, open + 1)}<defs><style>${rules}</style></defs>${svg.slice(open + 1)}`
}

// TikZJax 无中文字体，图内中文标签转成等义英文/符号
const CJK_MAP = [  ['侧视图（左）', 'Side(L)'],
  ['侧视图', 'Side'],
  ['正视图', 'Front'],
  ['俯视图', 'Top'],
  ['主视图', 'Front'],
  ['左视图', 'Left'],
  ['右视图', 'Right'],
  ['三视图', 'Views'],
  ['频率/组距', 'Freq/Width'],
  ['频率', 'Freq'],
  ['组距', 'Width'],
  ['频数', 'Count'],
  ['开始', 'Start'],
  ['结束', 'End'],
  ['输入', 'Input'],
  ['输出', 'Output'],
  ['年份', 'Year'],
  ['长度', 'Length'],
  ['面积', 'Area'],
  ['体积', 'Volume'],
  ['是', 'Y'],
  ['否', 'N'],
  ['北', 'N'],
  ['东', 'E'],
  ['南', 'S'],
  ['西', 'W'],
  ['左', 'L'],
  ['右', 'R'],
  ['上', 'Up'],
  ['下', 'Down'],
  ['图', 'Fig'],
]

// 常见数学/单位符号转 ASCII，避免 pdfTeX 处理多字节字符
const SYMBOL_MAP = [
  ['×', 'x'],
  ['÷', '/'],
  ['≤', '<='],
  ['≥', '>='],
  ['≠', '!='],
  ['≈', 'approx'],
  ['±', '+-'],
  ['°', 'deg'],
  ['∠', 'angle'],
  ['△', 'triangle'],
  ['▲', 'triangle'],
  ['⊥', 'perp'],
  ['∥', '||'],
  ['√', 'sqrt'],
  ['π', 'pi'],
  ['α', 'alpha'],
  ['β', 'beta'],
  ['γ', 'gamma'],
  ['θ', 'theta'],
  ['λ', 'lambda'],
  ['μ', 'mu'],
  ['ω', 'omega'],
  ['φ', 'phi'],
  ['Φ', 'Phi'],
  ['Δ', 'Delta'],
  ['Ω', 'Omega'],
  ['∑', 'sum'],
  ['∞', 'inf'],
  ['∩', 'cap'],
  ['∪', 'cup'],
  ['∈', 'in'],
  ['∅', 'empty'],
  ['→', '->'],
  ['←', '<-'],
  ['↑', 'up'],
  ['↓', 'down'],
  ['²', '2'],
  ['³', '3'],
  ['½', '1/2'],
  ['¼', '1/4'],
  ['′', "'"],
  ['″', "''"],
]

function normalizeSource(source) {
  let cleaned = source.replace(
    /font=\\(?:normalsize|small|footnotesize|scriptsize|large|Large|tiny),?\s*/g,
    ' ',
  )
  cleaned = cleaned.replace(
    /\\(?:normalsize|small|footnotesize|scriptsize|tiny|large|Large|LARGE|huge|Huge|ttfamily|bfseries|itshape)\b\s*/g,
    '',
  )
  cleaned = cleaned.replace(/\\texttt\{([^{}]*)\}/g, '$1')
  // 圈号题标 ①②③④ 用普通括号代替（\textcircled 会触发缺失的 typewriter 字体）
  cleaned = cleaned.replace(/\\textcircled\s*\{([^{}]*)\}/g, '($1)')
  cleaned = cleaned.replace(/\\circled\s*\{([^{}]*)\}/g, '($1)')
  // unicode-math 的 \symbfit 在 TikZJax 中不存在，退化为 \boldsymbol
  cleaned = cleaned.replace(/\\symbfit\s*\{/g, '\\boldsymbol{')
  // 自定义字号命令整体去除
  cleaned = cleaned.replace(/\\fontsize\s*\{[^{}]*\}\s*\{[^{}]*\}\s*\\selectfont/g, ' ')
  for (const [from, to] of CJK_MAP) {
    cleaned = cleaned.split(from).join(to)
  }
  for (const [from, to] of SYMBOL_MAP) {
    cleaned = cleaned.split(from).join(to)
  }
  // 全角标点转半角
  cleaned = cleaned
    .replace(/[，、]/g, ', ')
    .replace(/。/g, '. ')
    .replace(/（/g, '(')
    .replace(/）/g, ')')
    .replace(/：/g, ': ')
    .replace(/；/g, '; ')
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/[—–]/g, '-')
    .replace(/…/g, '...')
  // 其余未收录的中文与特殊字符直接去掉，避免 pdfTeX 处理多字节字符报错
  cleaned = cleaned.replace(/[\u4e00-\u9fff]+/g, ' ')
  cleaned = cleaned.replace(/[^\x00-\x7f]/g, ' ')
  return cleaned
}

// 上游仓库 templates/diagrams/dimension_styles.tex 中定义的样式（去掉字号命令）
const DEFAULT_STYLE = `\\tikzset{
  dimension line/.style={line width=.6pt,{Latex[length=1.8mm]}-{Latex[length=1.8mm]}},
  dimension label/.style={midway,fill=white,draw=none,text=black,inner xsep=1.5pt,inner ysep=1.5pt},
  dimension label vertical/.style={dimension label,inner ysep=3pt},
  dimension extension/.style={line width=.45pt}
}
`

// 上游仓库 statistical-charts.tex 中的统计图模板样式与宏（去掉字号命令、去掉 pgf-pie 相关）
const STAT_STYLE = `\\pgfplotsset{
  exam statistical common/.style={scaled ticks=false},
  exam statistical histogram/.style={exam statistical common},
  exam statistical bar/.style={exam statistical common},
  exam statistical line/.style={exam statistical common},
  exam statistical scatter/.style={exam statistical common},
  exam statistical template axis/.style={
    exam statistical common,
    scale only axis, width=80mm, height=50mm,
    axis lines=left, axis line style={line width=0.6pt,-{Stealth}},
    tick style={line width=0.6pt}, tick align=outside,
    yticklabel style={/pgf/number format/fixed,/pgf/number format/precision=4},
    clip=false, enlargelimits=false,
    every axis plot/.append style={black,line width=0.6pt},
    legend style={draw=none},
    title style={yshift=14pt},
  },
  exam statistical template bar/.style={exam statistical template axis,ybar,bar width=8mm},
  exam statistical template histogram/.style={exam statistical template axis,ybar interval,x tick label as interval=false,grid=none},
  exam statistical template line/.style={exam statistical template axis,sharp plot},
  exam statistical template scatter/.style={exam statistical template axis,only marks,mark=*,mark size=1.5pt},
  exam statistical template wide/.style={width=110mm,height=68.75mm},
  exam statistical template paired/.style={width=52mm,height=50mm},
  exam statistical template paired bar/.style={exam statistical template paired,bar width=4mm},
  exam statistical template paired monthly bar/.style={exam statistical template paired,bar width=3mm},
  exam statistical template dense/.style={width=136mm,height=85mm},
  exam statistical template paired dense/.style={width=56mm,height=85mm},
  exam statistical template paired dense compact/.style={width=50mm,height=85mm},
  exam statistical template stacked/.style={ybar stacked,bar width=14mm},
  exam statistical template option/.style={width=24mm,height=15mm},
}
\\newcommand{\\examstatyticklabel}[4]{%
  \\ifdim #4pt=0pt\\relax\\else
    \\draw[line width=0.6pt]
      ([xshift=-1.5mm]axis cs:#1,#2) --
      ([xshift=-4mm,yshift=#4pt]axis cs:#1,#2);%
  \\fi
  \\node[anchor=east,inner sep=0pt]
    at ([xshift=-4mm,yshift=#4pt]axis cs:#1,#2) {#3};%
}
\\tikzset{
  exam statistical xlabel/.style={anchor=north west,inner sep=0pt,xshift=4pt,yshift=-1pt},
  exam statistical ylabel/.style={anchor=south west,inner sep=0pt,xshift=2pt,yshift=2pt},
  exam statistical legend label/.style={anchor=west,inner sep=0pt,xshift=2pt},
  exam statistical template pie/.style={x=1cm,y=1cm,line width=0.6pt},
  exam statistical pie slice/.style={draw=black,line width=0.6pt},
}
\\newcommand{\\examstatxlabel}[2][]{%
  \\node[exam statistical xlabel,#1] at (current axis.right of origin) {#2};%
}
\\newcommand{\\examstatylabel}[2][]{%
  \\node[exam statistical ylabel,#1] at (current axis.above origin) {#2};%
}
\\newcommand{\\examstatxbreak}[3][]{%
  \\draw[white,line width=3.2pt]
    ([xshift=-10pt]axis cs:#2,#3) -- ([xshift=10pt]axis cs:#2,#3);%
  \\draw[line width=0.65pt,line cap=round,line join=round,#1]
    ([xshift=-9pt]axis cs:#2,#3)
    -- ++(3pt,0pt) -- ++(3pt,1.4pt) -- ++(3pt,-2.8pt)
    -- ++(3pt,2.8pt) -- ++(3pt,-1.4pt) -- ++(3pt,0pt);%
}
\\newsavebox{\\examstatleftpanel}
\\newsavebox{\\examstatrightpanel}
\\newlength{\\examstatpanelwidth}
\\newcommand{\\examstatpanels}[2]{%
  \\begingroup
  \\sbox{\\examstatleftpanel}{#1}%
  \\sbox{\\examstatrightpanel}{#2}%
  \\setlength{\\examstatpanelwidth}{120mm}%
  \\begin{tabular}{@{}c@{}}\\usebox{\\examstatleftpanel}\\\\[6mm]\\usebox{\\examstatrightpanel}\\end{tabular}%
  \\endgroup
}
`

// 上游模板默认加载的常用库
const DEFAULT_LIBS = [
  'arrows.meta',
  'calc',
  'intersections',
  'positioning',
  'shapes.geometric',
  'shapes.misc',
  'angles',
  'quotes',
  'patterns',
  'decorations.pathreplacing',
  'decorations.pathmorphing',
  'shadings',
]

function prepare(source) {
  let cleaned = normalizeSource(source)
  // \usetikzlibrary 需放在导言区
  const libs = [...DEFAULT_LIBS]
  cleaned = cleaned.replace(/\\usetikzlibrary\{([^}]*)\}\s*/g, (_, list) => {
    libs.push(...list.split(',').map((s) => s.trim()).filter(Boolean))
    return ''
  })
  // \bm{...} 依赖 bm 宏包（TikZJax 未内置），退化为 amsbsy 的 \boldsymbol
  cleaned = cleaned.replace(/\\bm\s*\{/g, '\\boldsymbol{')
  // 图内用到坐标轴环境时才加载 pgfplots（体积大）
  let extra = ''
  if (/\\begin\{(?:axis|semilogxaxis|semilogyaxis|loglogaxis)\}/.test(cleaned)) {
    extra = '\\usepackage{pgfplots}\n\\pgfplotsset{compat=1.16}\n'
    if (/examstat|exam statistical/.test(cleaned)) {
      extra += STAT_STYLE
    }
  }
  const preamble =
    `\\usepackage{amsmath,amssymb}\n${extra}` +
    `\\usetikzlibrary{${[...new Set(libs)].join(',')}}\n${DEFAULT_STYLE}`
  return { preamble, body: cleaned }
}

async function main() {
  const jobsFile = process.argv[2]
  if (!jobsFile) {
    console.error('缺少 jobs.json 参数')
    process.exit(1)
  }
  const jobs = JSON.parse(fs.readFileSync(jobsFile, 'utf8'))
  const results = []
  // 逐条落盘：渲染器在个别输入上会硬崩溃（WASM 内抛出未捕获异常），
  // 崩溃后由调用方依据 jsonl 中缺少结果的条目续跑。
  const journal = jobsFile + '.result.jsonl'
  fs.writeFileSync(journal, '')

  for (const job of jobs) {
    fs.appendFileSync(journal, JSON.stringify({ id: job.id, state: 'start' }) + '\n')
    try {
      const { preamble, body } = prepare(job.source)
      const source = `${preamble}\\begin{document}\n${body}\n\\end{document}`
      const svg = await tex2svg(source, { showConsole: false })
      fs.mkdirSync(path.dirname(job.out), { recursive: true })
      fs.writeFileSync(job.out, embedFonts(svg))
      results.push({ id: job.id, ok: true, bytes: svg.length })
    } catch (e) {
      results.push({ id: job.id, ok: false, error: String(e).slice(0, 200) })
    }
    fs.appendFileSync(journal, JSON.stringify(results[results.length - 1]) + '\n')
  }

  fs.writeFileSync(jobsFile + '.result.json', JSON.stringify(results, null, 2))
  const ok = results.filter((r) => r.ok).length
  console.log(`rendered ${ok}/${results.length}`)
}

if (require.main === module) {
  main().catch((e) => {
    console.error(e)
    process.exit(1)
  })
}

module.exports = { normalizeSource, prepare, embedFonts }
