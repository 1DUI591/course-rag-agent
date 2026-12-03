/**
 * Markdown 渲染：markdown-it + 代码高亮 + DOMPurify 消毒。
 *
 * 输出走 v-html 绑定，必须过 DOMPurify——回答由 LLM 生成，
 * 不能当作可信 HTML 直接注入页面（课程资料里可能含代码、表格）。
 */
import DOMPurify from 'dompurify'
import hljs from 'highlight.js'
import MarkdownIt from 'markdown-it'

const md = new MarkdownIt({
  html: false, // 原始 HTML 一律转义，安全底线
  linkify: true,
  breaks: true,
  highlight(code: string, lang: string): string {
    if (lang && hljs.getLanguage(lang)) {
      try {
        const { value } = hljs.highlight(code, { language: lang })
        return `<pre class="hljs"><code>${value}</code></pre>`
      } catch {
        /* 高亮失败就退回自动检测 */
      }
    }
    try {
      const { value } = hljs.highlightAuto(code)
      return `<pre class="hljs"><code>${value}</code></pre>`
    } catch {
      return '' // 空输出由 markdown-it 用转义后的原文兜底
    }
  },
})

/** 渲染完整文本为 HTML（已消毒）。 */
export function renderMarkdown(text: string): string {
  return DOMPurify.sanitize(md.render(text))
}

/**
 * 流式渲染：只渲染已完成段落，最后一段（可能还在生成）当纯文本展示。
 * 防止 markdown 半成品（如未闭合的代码块、表格）闪烁或破坏页面结构。
 */
export function renderStreamingMarkdown(text: string): string {
  const paragraphs = text.split('\n\n')
  if (paragraphs.length === 0) return ''
  const done = paragraphs.slice(0, -1).join('\n\n')
  const current = paragraphs[paragraphs.length - 1] ?? ''
  return `${renderMarkdown(done)}${escapeHtml(current)}`
}

/** 纯文本转义，供未完成的段落使用 */
function escapeHtml(text: string): string {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}
