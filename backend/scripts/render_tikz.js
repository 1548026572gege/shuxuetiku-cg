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

async function main() {
  const jobsFile = process.argv[2]
  if (!jobsFile) {
    console.error('缺少 jobs.json 参数')
    process.exit(1)
  }
  const jobs = JSON.parse(fs.readFileSync(jobsFile, 'utf8'))
  const results = []

  for (const job of jobs) {
    try {
      // TikZJax 的极简格式未定义 \normalsize 等字号命令，统一去掉字体选项
      let cleaned = job.source.replace(
        /font=\\(?:normalsize|small|footnotesize|scriptsize|large|Large|tiny),?\s*/g,
        ' ',
      )
      // arrows.meta 的箭头样式在 TikZJax 中不可用，退回默认箭头
      cleaned = cleaned.replace(/>=Stealth\s*,?\s*/g, ' ')
      // \usetikzlibrary 需放在导言区
      const libs = []
      cleaned = cleaned.replace(/\\usetikzlibrary\{([^}]*)\}\s*/g, (_, list) => {
        libs.push(...list.split(',').map((s) => s.trim()).filter(Boolean))
        return ''
      })
      const preamble = libs.length ? `\\usetikzlibrary{${[...new Set(libs)].join(',')}}\n` : ''
      const source = `${preamble}\\begin{document}\n${cleaned}\n\\end{document}`
      const svg = await tex2svg(source, { showConsole: false })
      fs.mkdirSync(path.dirname(job.out), { recursive: true })
      fs.writeFileSync(job.out, svg)
      results.push({ id: job.id, ok: true, bytes: svg.length })
    } catch (e) {
      results.push({ id: job.id, ok: false, error: String(e).slice(0, 200) })
    }
  }

  fs.writeFileSync(jobsFile + '.result.json', JSON.stringify(results, null, 2))
  const ok = results.filter((r) => r.ok).length
  console.log(`rendered ${ok}/${results.length}`)
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
