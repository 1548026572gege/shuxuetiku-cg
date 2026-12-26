/**
 * 按试卷参数绘制 A3 两页答题卡（Canvas，毫米制排版），并提供零依赖 PDF 导出。
 * 版面与独立工具 gaokao-answer-sheet.html 保持一致，参数来自
 * `GET /api/papers/custom/{id}/answer-sheet`。
 */

import type { AnswerSheetSpec } from '../api/types'

export type SheetLineStyle = 'rule' | 'blank' | 'grid'

export interface SheetRenderOptions {
  /** 每毫米像素数：6≈150dpi、8≈200dpi、12≈300dpi */
  ppm?: number
  lineStyle?: SheetLineStyle
  /** 准考证号方格数量 */
  ticketDigits?: number
}

const PAGE_W_MM = 297
const PAGE_H_MM = 420
const MARGIN = 14
const CONTENT_W = PAGE_W_MM - MARGIN * 2
const BOTTOM_Y = 386
const FONT_SONG = '"Songti SC", "SimSun", "STSong", "Noto Serif CJK SC", serif'
const FONT_HEI = '"PingFang SC", "Heiti SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
const CN_NUM = ['一', '二', '三', '四', '五', '六']
const BLOCK_LABELS: Record<string, string> = { single: '单项选择题', multi: '多项选择题', blank: '填空题' }

interface Env {
  ctx: CanvasRenderingContext2D
  ppm: number
  lineStyle: SheetLineStyle
  ticketDigits: number
}

function mm(env: Env, v: number): number {
  return v * env.ppm
}

function setFont(env: Env, sizeMm: number, bold?: boolean, song?: boolean) {
  env.ctx.font = `${bold ? '700' : '400'} ${mm(env, sizeMm)}px ${song ? FONT_SONG : FONT_HEI}`
}

interface TextOpts {
  bold?: boolean
  song?: boolean
  color?: string
  align?: CanvasTextAlign
  baseline?: CanvasTextBaseline
}

function drawText(env: Env, str: string, xMm: number, yMm: number, sizeMm: number, opts: TextOpts = {}) {
  const { ctx } = env
  ctx.save()
  setFont(env, sizeMm, opts.bold, opts.song)
  ctx.fillStyle = opts.color ?? '#000'
  ctx.textAlign = opts.align ?? 'left'
  ctx.textBaseline = opts.baseline ?? 'alphabetic'
  ctx.fillText(str, mm(env, xMm), mm(env, yMm))
  ctx.restore()
}

/** 超宽时自动缩小字号，避免长句压到边框外 */
function drawTextFit(
  env: Env, str: string, xMm: number, yMm: number, sizeMm: number, maxWMm: number, opts: TextOpts = {},
) {
  const { ctx } = env
  let size = sizeMm
  ctx.save()
  while (size > 1.8) {
    setFont(env, size, opts.bold, opts.song)
    if (ctx.measureText(str).width / env.ppm <= maxWMm) break
    size -= 0.1
  }
  ctx.restore()
  drawText(env, str, xMm, yMm, size, opts)
}

function drawRect(
  env: Env, x: number, y: number, w: number, h: number,
  stroke?: string | null, fill?: string | null, lwMm = 0.3, dash?: number[],
) {
  const { ctx } = env
  ctx.save()
  ctx.beginPath()
  if (dash) ctx.setLineDash(dash.map((d) => mm(env, d)))
  if (fill) {
    ctx.fillStyle = fill
    ctx.fillRect(mm(env, x), mm(env, y), mm(env, w), mm(env, h))
  }
  if (stroke) {
    ctx.strokeStyle = stroke
    ctx.lineWidth = mm(env, lwMm)
    ctx.strokeRect(mm(env, x), mm(env, y), mm(env, w), mm(env, h))
  }
  ctx.restore()
}

function drawLine(
  env: Env, x1: number, y1: number, x2: number, y2: number,
  color = '#000', lwMm = 0.3, dash?: number[],
) {
  const { ctx } = env
  ctx.save()
  ctx.beginPath()
  if (dash) ctx.setLineDash(dash.map((d) => mm(env, d)))
  ctx.strokeStyle = color
  ctx.lineWidth = mm(env, lwMm)
  ctx.moveTo(mm(env, x1), mm(env, y1))
  ctx.lineTo(mm(env, x2), mm(env, y2))
  ctx.stroke()
  ctx.restore()
}

function roundedBox(
  env: Env, x: number, y: number, w: number, h: number, rMm: number,
  stroke?: string | null, fill?: string | null, lwMm = 0.25,
) {
  const { ctx } = env
  const r = mm(env, rMm)
  const X = mm(env, x)
  const Y = mm(env, y)
  const W = mm(env, w)
  const H = mm(env, h)
  ctx.save()
  ctx.beginPath()
  ctx.moveTo(X + r, Y)
  ctx.arcTo(X + W, Y, X + W, Y + H, r)
  ctx.arcTo(X + W, Y + H, X, Y + H, r)
  ctx.arcTo(X, Y + H, X, Y, r)
  ctx.arcTo(X, Y, X + W, Y, r)
  ctx.closePath()
  if (fill) {
    ctx.fillStyle = fill
    ctx.fill()
  }
  if (stroke) {
    ctx.strokeStyle = stroke
    ctx.lineWidth = mm(env, lwMm)
    ctx.stroke()
  }
  ctx.restore()
}

function drawLocators(env: Env) {
  const s = 6
  const corners: [number, number][] = [
    [7, 7],
    [PAGE_W_MM - 7 - s, 7],
    [7, PAGE_H_MM - 7 - s],
    [PAGE_W_MM - 7 - s, PAGE_H_MM - 7 - s],
  ]
  corners.forEach(([x, y]) => drawRect(env, x, y, s, s, null, '#000'))
  drawRect(env, PAGE_W_MM - 6.5, 118, 2.5, 26, null, '#000')
  drawRect(env, PAGE_W_MM - 6.5, 276, 2.5, 26, null, '#000')
  drawRect(env, 4, 160, 2, 18, null, '#000')
  drawRect(env, 4, 300, 2, 18, null, '#000')
}

function metaLine(spec: AnswerSheetSpec): string {
  const parts = [`满分 ${spec.total_score} 分`]
  if (spec.duration) parts.push(`建议 ${spec.duration} 分钟`)
  if (spec.subtitle) parts.push(spec.subtitle)
  return parts.join(' · ')
}

function drawHeader(env: Env, spec: AnswerSheetSpec, isBack: boolean) {
  drawLocators(env)
  if (!isBack) {
    drawTextFit(env, `${spec.title} · 答题卡`, PAGE_W_MM / 2, 24, 5.2, CONTENT_W, {
      bold: true, align: 'center', song: true,
    })
    drawText(env, metaLine(spec), PAGE_W_MM / 2, 30.5, 3.0, { align: 'center', color: '#444' })
    drawText(env, '（背面也有姓名、座位号填写栏，请务必填写）', PAGE_W_MM / 2, 35, 2.8, {
      align: 'center', color: '#666',
    })
  } else {
    drawTextFit(env, `${spec.title}（答题卡 · 背面）`, PAGE_W_MM / 2, 21, 4.4, CONTENT_W, {
      bold: true, align: 'center', song: true,
    })
    drawRect(env, MARGIN, 25, CONTENT_W, 14, '#000', null, 0.4)
    drawText(env, '姓名：', MARGIN + 4, 34.5, 3.6, { bold: true })
    drawLine(env, MARGIN + 21, 36, MARGIN + 78, 36, '#333', 0.25)
    drawText(env, '准考证号：', MARGIN + 88, 34.5, 3.6, { bold: true })
    drawLine(env, MARGIN + 112, 36, MARGIN + 180, 36, '#333', 0.25)
    drawText(env, '座位号：', MARGIN + 194, 34.5, 3.6, { bold: true })
    drawLine(env, MARGIN + 216, 36, MARGIN + 255, 36, '#333', 0.25)
    drawText(env, '请在各题规定区域内作答', MARGIN + CONTENT_W - 3, 34.5, 2.8, {
      align: 'right', color: '#555',
    })
  }
}

function drawInfoBlock(env: Env): number {
  const y = 40
  const h = 42
  drawRect(env, MARGIN, y, CONTENT_W, h, '#000', null, 0.45)

  const lx = MARGIN + 4
  drawText(env, '姓名', lx, y + 8, 3.4, { bold: true })
  drawLine(env, lx + 14, y + 9.5, lx + 68, y + 9.5, '#222', 0.3)
  drawText(env, '考场号', lx + 76, y + 8, 3.4, { bold: true })
  drawLine(env, lx + 92, y + 9.5, lx + 124, y + 9.5, '#222', 0.3)
  drawText(env, '座位号', lx + 130, y + 8, 3.4, { bold: true })
  drawLine(env, lx + 146, y + 9.5, lx + 175, y + 9.5, '#222', 0.3)

  drawText(env, '准考证号', lx, y + 17.5, 3.4, { bold: true })
  const digits = env.ticketDigits
  const cellW = Math.min(9.2, 148 / digits)
  for (let i = 0; i < digits; i++) {
    drawRect(env, lx + 22 + i * cellW, y + 12, cellW, 10, '#333', null, 0.25)
  }
  drawText(env, '（请用 0.5 毫米黑色签字笔工整填写）', lx, y + 28.5, 2.7, { color: '#555' })
  drawText(env, '缺考标记', lx, y + 36, 3.0, { color: '#444' })
  drawRect(env, lx + 17, y + 32.6, 4.6, 4.6, '#000', null, 0.3)
  drawText(env, '（由监考员填涂）', lx + 23.5, y + 36, 2.7, { color: '#555' })

  drawLine(env, MARGIN + 181, y, MARGIN + 181, y + h, '#000', 0.35)

  const bx = MARGIN + 185
  const bw = CONTENT_W - 189
  drawText(env, '贴条形码区', bx + bw / 2, y + 7, 3.6, { bold: true, align: 'center' })
  drawRect(env, bx + 3, y + 9, bw - 6, 22, '#666', null, 0.3, [2, 1.5])
  drawText(env, '（正面朝上，切勿贴出虚线框外）', bx + bw / 2, y + 36, 2.6, {
    align: 'center', color: '#555',
  })

  const ny = y + h + 3
  drawRect(env, MARGIN, ny, CONTENT_W, 22, '#000', null, 0.35)
  drawText(env, '注 意 事 项', MARGIN + 3, ny + 5.5, 3.3, { bold: true })
  const notes = [
    '1．答题前，考生先将自己的姓名、准考证号、考场号、座位号填写清楚，并认真核对条形码上的信息，在指定位置贴好条形码。',
    '2．选择题必须用 2B 铅笔填涂；非选择题必须用 0.5 毫米黑色字迹签字笔作答，字体工整、笔迹清楚；作图用 2B 铅笔加黑加粗。',
    '3．请按题号顺序在各题目的答题区域内作答，超出黑色矩形边框限定区域的答案无效；保持卡面清洁，不要折叠、弄破，严禁在定位点周围涂写。',
  ]
  notes.forEach((line, i) => {
    drawTextFit(env, line, MARGIN + 3, ny + 11 + i * 4.5, 2.7, CONTENT_W - 6)
  })
  return ny + 22
}

function startNo(spec: AnswerSheetSpec, type: string): number {
  let n = 1
  for (const block of spec.order) {
    if (block === type) return n
    if (block === 'single') n += spec.single.count
    else if (block === 'multi') n += spec.multi.count
    else if (block === 'blank') n += spec.blank.count
    else if (block === 'solve') n += spec.solve_scores.length
  }
  return n
}

function blockScore(spec: AnswerSheetSpec, block: 'single' | 'multi' | 'blank'): number {
  const value = spec[block].score
  if (typeof value === 'number') return value
  return 5
}

function drawChoiceSection(env: Env, spec: AnswerSheetSpec, y: number, block: 'single' | 'multi', secNo: string): number {
  const count = spec[block].count
  if (count <= 0) return y
  const base = startNo(spec, block)
  const score = blockScore(spec, block)
  const head = `${secNo}、${BLOCK_LABELS[block]}（请用 2B 铅笔填涂，共 ${count} 小题，每小题 ${score} 分）`
  drawTextFit(env, head, MARGIN + 2, y + 5, 3.5, CONTENT_W - 86, { bold: true })
  drawText(env, '正确填涂：', MARGIN + CONTENT_W - 76, y + 5, 2.9, { color: '#333' })
  drawRect(env, MARGIN + CONTENT_W - 58, y + 1.6, 5.2, 4.2, '#000', '#000', 0.2)
  drawText(env, '错误填涂：', MARGIN + CONTENT_W - 49, y + 5, 2.9, { color: '#333' })
  drawText(env, '✗  √  —', MARGIN + CONTENT_W - 31, y + 5, 3.0, { color: '#333' })
  if (block === 'multi') {
    drawText(env, '全部选对得满分，部分选对得部分分，有选错得 0 分', MARGIN + 2, y + 9.5, 2.6, { color: '#444' })
  }
  y += block === 'multi' ? 12 : 8

  const perRow = count >= 8 ? 4 : Math.max(1, Math.min(4, count))
  const rowH = 15
  const colW = CONTENT_W / perRow
  const rows = Math.ceil(count / perRow)
  drawRect(env, MARGIN, y, CONTENT_W, rows * rowH, '#000', null, 0.4)
  for (let r = 0; r < rows; r++) {
    if (r > 0) drawLine(env, MARGIN, y + r * rowH, MARGIN + CONTENT_W, y + r * rowH, '#000', 0.25)
    for (let c = 0; c < perRow; c++) {
      const idx = r * perRow + c
      if (c > 0) {
        drawLine(env, MARGIN + c * colW, y + r * rowH, MARGIN + c * colW, y + (r + 1) * rowH, '#000', 0.25)
      }
      if (idx >= count) continue
      const cx = MARGIN + c * colW
      const cy = y + r * rowH
      drawText(env, String(base + idx), cx + 4, cy + 9.2, 3.8, { bold: true })
      const optGap = Math.min(12.5, (colW - 20) / 4)
      for (let k = 0; k < 4; k++) {
        const ox = cx + 15 + k * optGap
        drawText(env, 'ABCD'[k], ox + 3.2, cy + 6.2, 3.0, { color: '#333' })
        roundedBox(env, ox, cy + 7.6, 7.4, 4.8, 1.8, '#000', null, 0.3)
      }
    }
  }
  return y + rows * rowH + 5
}

function drawBlankSection(env: Env, spec: AnswerSheetSpec, y: number, secNo: string): number {
  const count = spec.blank.count
  if (count <= 0) return y
  const base = startNo(spec, 'blank')
  const score = blockScore(spec, 'blank')
  drawTextFit(
    env,
    `${secNo}、填空题（共 ${count} 小题，每小题 ${score} 分，请把答案直接写在横线上）`,
    MARGIN + 2, y + 5, 3.5, CONTENT_W - 4, { bold: true },
  )
  y += 8

  const perRow = count >= 9 ? 3 : Math.max(1, Math.min(3, count))
  const rowH = 24
  const colW = CONTENT_W / perRow
  const rows = Math.ceil(count / perRow)
  drawRect(env, MARGIN, y, CONTENT_W, rows * rowH, '#000', null, 0.4)
  for (let r = 0; r < rows; r++) {
    if (r > 0) drawLine(env, MARGIN, y + r * rowH, MARGIN + CONTENT_W, y + r * rowH, '#000', 0.3)
    for (let c = 0; c < perRow; c++) {
      const idx = r * perRow + c
      if (c > 0) {
        drawLine(env, MARGIN + c * colW, y + r * rowH, MARGIN + c * colW, y + (r + 1) * rowH, '#000', 0.3)
      }
      if (idx >= count) continue
      const cx = MARGIN + c * colW
      const cy = y + r * rowH
      drawText(env, String(base + idx), cx + 4, cy + 6.5, 3.8, { bold: true })
      drawLine(env, cx + 13, cy + 11, cx + colW - 6, cy + 11, '#444', 0.25)
      drawLine(env, cx + 13, cy + 19, cx + colW - 6, cy + 19, '#888', 0.18, [1.5, 1.5])
    }
  }
  return y + rows * rowH + 5
}

function drawSolveBox(env: Env, x: number, y: number, w: number, h: number, no: number, score: number) {
  drawRect(env, x, y, w, h, '#000', null, 0.55)
  drawRect(env, x, y, 12, 9, '#000', null, 0.4)
  drawText(env, String(no), x + 6, y + 6.4, 3.8, { bold: true, align: 'center' })
  drawText(env, `（${score} 分）`, x + 14, y + 6.4, 3.0, { color: '#444' })

  const innerTop = y + 10
  const innerBottom = y + h - 2
  if (innerBottom - innerTop < 6) return
  if (env.lineStyle === 'rule') {
    for (let ly = innerTop + 6; ly < innerBottom; ly += 8.5) {
      drawLine(env, x + 3, ly, x + w - 3, ly, '#cfd4da', 0.15)
    }
  } else if (env.lineStyle === 'grid') {
    for (let ly = innerTop; ly < innerBottom; ly += 8.5) {
      drawLine(env, x + 3, ly, x + w - 3, ly, '#d8dde3', 0.15)
    }
    for (let lx = x + 12; lx < x + w - 3; lx += 8.5) {
      drawLine(env, lx, innerTop, lx, innerBottom, '#e4e8ec', 0.12)
    }
  }
}

function drawFooter(env: Env, pageNo: number) {
  drawText(env, '请在各题目的答题区域内作答，超出黑色矩形边框限定区域的答案无效',
    PAGE_W_MM / 2, 394, 2.7, { align: 'center', color: '#555' })
  drawText(env, '姓名：__________    座位号：__________', MARGIN + 2, 402, 2.9, { color: '#444' })
  drawText(env, `第 ${pageNo} 页  共 2 页`, PAGE_W_MM - MARGIN - 2, 402, 3.1, { align: 'right', bold: true })
}

/** 在两张画布上绘制答题卡正反面 */
export function renderAnswerSheet(
  canvases: [HTMLCanvasElement, HTMLCanvasElement],
  spec: AnswerSheetSpec,
  options: SheetRenderOptions = {},
) {
  const ppm = options.ppm ?? 8
  const lineStyle = options.lineStyle ?? 'rule'
  const ticketDigits = options.ticketDigits ?? 14

  canvases.forEach((canvas) => {
    canvas.width = PAGE_W_MM * ppm
    canvas.height = PAGE_H_MM * ppm
  })

  const makeEnv = (canvas: HTMLCanvasElement): Env => {
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('浏览器不支持 Canvas')
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    return { ctx, ppm, lineStyle, ticketDigits }
  }

  const front = makeEnv(canvases[0])
  const back = makeEnv(canvases[1])
  drawHeader(front, spec, false)
  drawHeader(back, spec, true)

  let y = drawInfoBlock(front)
  let seq = 0
  let solveTitleNo = '四'

  for (const block of spec.order) {
    if (block === 'single' && spec.single.count > 0) {
      y = drawChoiceSection(front, spec, y, 'single', CN_NUM[seq++] ?? '')
    } else if (block === 'multi' && spec.multi.count > 0) {
      y = drawChoiceSection(front, spec, y, 'multi', CN_NUM[seq++] ?? '')
    } else if (block === 'blank' && spec.blank.count > 0) {
      y = drawBlankSection(front, spec, y, CN_NUM[seq++] ?? '')
    } else if (block === 'solve' && spec.solve_scores.length > 0) {
      solveTitleNo = CN_NUM[Math.min(seq++, CN_NUM.length - 1)]
    }
  }

  const solveScores = spec.solve_scores
  const solveBase = startNo(spec, 'solve')
  const avail1 = BOTTOM_Y - y
  const TITLE_H = 10
  const MIN_BOX = 52
  let firstPageSolve = 0
  if (solveScores.length > 0 && avail1 - TITLE_H >= MIN_BOX) {
    firstPageSolve = Math.min(solveScores.length, Math.floor((avail1 - TITLE_H) / MIN_BOX))
    if (firstPageSolve > 0 && (avail1 - TITLE_H) / firstPageSolve < MIN_BOX) firstPageSolve -= 1
    firstPageSolve = Math.max(0, firstPageSolve)
  }

  if (firstPageSolve > 0) {
    drawText(front, `${solveTitleNo}、解答题（解答应写出文字说明、证明过程或演算步骤）`,
      MARGIN + 2, y + 4.5, 3.5, { bold: true })
    const boxY = y + TITLE_H
    const boxH = (BOTTOM_Y - boxY) / firstPageSolve
    for (let i = 0; i < firstPageSolve; i++) {
      drawSolveBox(front, MARGIN, boxY + i * boxH, CONTENT_W, boxH - 1.5, solveBase + i, solveScores[i])
    }
  } else if (solveScores.length > 0) {
    drawText(front, '解答题请在第 2 页相应题号区域内作答', PAGE_W_MM / 2, 390, 3.4, {
      align: 'center', color: '#666',
    })
  }
  drawFooter(front, 1)

  const rest = solveScores.slice(firstPageSolve)
  const y2 = 53
  if (rest.length > 0) {
    drawText(back, `${solveTitleNo}、解答题（续）`, MARGIN + 2, 48, 3.5, { bold: true })
    const avail2 = BOTTOM_Y - y2 - 4
    const totalScore = rest.reduce((a, b) => a + (b || 10), 0) || rest.length
    const gap = 2
    const usable = Math.max(0, avail2 - gap * (rest.length - 1))
    let cy = y2
    rest.forEach((score, i) => {
      const h = usable * ((score || 10) / totalScore)
      if (h > 14) drawSolveBox(back, MARGIN, cy, CONTENT_W, h, solveBase + firstPageSolve + i, score)
      cy += h + gap
    })
  } else {
    if (solveScores.length === 0) {
      drawText(back, '附加作答区（本卷无解答题）', MARGIN + 2, 48, 3.3, { bold: true, color: '#666' })
    } else {
      drawText(back, '（本卷解答题已全部排在第 1 页，本页可作附加作答区）',
        PAGE_W_MM / 2, 48, 3.3, { align: 'center', color: '#666' })
    }
    drawRect(back, MARGIN, 55, CONTENT_W, Math.max(10, BOTTOM_Y - 58), '#000', null, 0.5)
    if (lineStyle === 'rule') {
      for (let ly = 67; ly < BOTTOM_Y - 4; ly += 8.5) {
        drawLine(back, MARGIN + 4, ly, MARGIN + CONTENT_W - 4, ly, '#d5dae0', 0.15)
      }
    }
  }
  drawFooter(back, 2)
}

/* ---------------------------------------------------------------- PDF 导出 */

const PDF_W = 841.89
const PDF_H = 1190.55

function base64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64)
  const arr = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i)
  return arr
}

function canvasRgbBytes(canvas: HTMLCanvasElement): Uint8Array {
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('浏览器不支持 Canvas')
  const { width: W, height: H } = canvas
  const data = ctx.getImageData(0, 0, W, H).data
  const rgb = new Uint8Array(W * H * 3)
  for (let i = 0, j = 0; i < data.length; i += 4, j += 3) {
    rgb[j] = data[i]
    rgb[j + 1] = data[i + 1]
    rgb[j + 2] = data[i + 2]
  }
  return rgb
}

async function deflateBytes(bytes: Uint8Array): Promise<Uint8Array> {
  const Ctor = (globalThis as unknown as { CompressionStream?: typeof CompressionStream }).CompressionStream
  if (!Ctor) throw new Error('浏览器不支持无损压缩')
  const stream = new Blob([bytes.slice().buffer as ArrayBuffer]).stream().pipeThrough(new Ctor('deflate'))
  return new Uint8Array(await new Response(stream).arrayBuffer())
}

/** PDF 文本串：中文用 UTF-16BE 十六进制串 */
function pdfText(str: string): string {
  let hex = 'FEFF'
  for (const ch of str) {
    const code = ch.codePointAt(0) ?? 0
    if (code > 0xffff) {
      const v = code - 0x10000
      hex += (0xd800 + (v >> 10)).toString(16).toUpperCase().padStart(4, '0')
      hex += (0xdc00 + (v & 0x3ff)).toString(16).toUpperCase().padStart(4, '0')
    } else {
      hex += code.toString(16).toUpperCase().padStart(4, '0')
    }
  }
  return `<${hex}>`
}

function pdfDate(date: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `D:${date.getFullYear()}${p(date.getMonth() + 1)}${p(date.getDate())}` +
    `${p(date.getHours())}${p(date.getMinutes())}${p(date.getSeconds())}+08'00'`
}

export function supportsLosslessPdf(): boolean {
  return typeof (globalThis as unknown as { CompressionStream?: unknown }).CompressionStream !== 'undefined'
}

/** 生成两页 A3 的 PDF；默认走 FlateDecode 无损编码，不支持时退回 JPEG */
export async function buildAnswerSheetPdf(
  canvases: [HTMLCanvasElement, HTMLCanvasElement],
  options: { lossless?: boolean; title?: string } = {},
): Promise<Blob> {
  const lossless = Boolean(options.lossless) && supportsLosslessPdf()
  const enc = new TextEncoder()
  const chunks: BlobPart[] = []
  const objOffsets: number[] = []
  let offset = 0

  const push = (data: string | Uint8Array) => {
    const bytes = typeof data === 'string' ? enc.encode(data) : data
    // 统一转成 ArrayBuffer 再入 Blob，规避 Uint8Array<ArrayBufferLike> 的类型不兼容
    chunks.push(bytes.slice().buffer as ArrayBuffer)
    offset += bytes.length
  }

  const n = canvases.length
  const pageIds: number[] = []
  for (let i = 0; i < n; i++) pageIds.push(3 + 3 * i)
  const infoId = 3 + 3 * n

  push('%PDF-1.4\n')
  push(new Uint8Array([0x25, 0xe2, 0xe3, 0xcf, 0xd3, 0x0a]))

  const startObj = (num: number) => {
    objOffsets[num] = offset
    push(`${num} 0 obj\n`)
  }
  const endObj = () => push('endobj\n')

  startObj(1)
  push('<< /Type /Catalog /Pages 2 0 R >>\n')
  endObj()
  startObj(2)
  push(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${n} >>\n`)
  endObj()

  for (let i = 0; i < n; i++) {
    const canvas = canvases[i]
    const pageId = pageIds[i]
    const contentId = pageId + 1
    const imageId = pageId + 2
    const W = canvas.width
    const H = canvas.height
    const drawCmd = `q\n${PDF_W} 0 0 ${PDF_H} 0 0 cm\n/Im0 Do\nQ\n`

    let imageData: Uint8Array
    let imageHead: string
    if (lossless) {
      imageData = await deflateBytes(canvasRgbBytes(canvas))
      imageHead = `<< /Type /XObject /Subtype /Image /Width ${W} /Height ${H} ` +
        `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length ${imageData.length} >>\nstream\n`
    } else {
      imageData = base64ToBytes(canvas.toDataURL('image/jpeg', 0.95).split(',')[1])
      imageHead = `<< /Type /XObject /Subtype /Image /Width ${W} /Height ${H} ` +
        `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${imageData.length} >>\nstream\n`
    }

    startObj(pageId)
    push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PDF_W} ${PDF_H}] ` +
      `/Resources << /XObject << /Im0 ${imageId} 0 R >> >> /Contents ${contentId} 0 R >>\n`)
    endObj()

    startObj(contentId)
    push(`<< /Length ${enc.encode(drawCmd).length} >>\nstream\n${drawCmd}endstream\n`)
    endObj()

    startObj(imageId)
    push(imageHead)
    push(imageData)
    push('\nendstream\n')
    endObj()
  }

  const title = options.title ?? '答题卡'
  startObj(infoId)
  push(`<< /Title ${pdfText(title)} /Producer ${pdfText('数学题库答题卡')} ` +
    `/Creator ${pdfText('shuxuetiku')} /CreationDate (${pdfDate(new Date())}) >>\n`)
  endObj()

  const total = 3 * n + 3
  const xrefOffset = offset
  push(`xref\n0 ${total + 1}\n`)
  push('0000000000 65535 f \n')
  for (let id = 1; id <= total; id++) {
    push(`${String(objOffsets[id] ?? 0).padStart(10, '0')} 00000 n \n`)
  }
  push(`trailer\n<< /Size ${total + 1} /Root 1 0 R /Info ${infoId} 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`)

  return new Blob(chunks, { type: 'application/pdf' })
}

/** 文件名：把试卷名里的非法字符去掉 */
export function answerSheetFileName(title: string, suffix: string): string {
  return `${title}_答题卡${suffix}`.replace(/[\\/:*?"<>|（）()／]/g, '')
}
