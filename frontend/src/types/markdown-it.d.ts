/**
 * markdown-it 最小类型声明（项目未安装 @types/markdown-it）
 * 如后续安装 @types/markdown-it，可删除本文件
 */
declare module 'markdown-it' {
  interface MarkdownItOptions {
    html?: boolean
    linkify?: boolean
    breaks?: boolean
  }

  export default class MarkdownIt {
    constructor(options?: MarkdownItOptions)
    render(src: string): string
  }
}
