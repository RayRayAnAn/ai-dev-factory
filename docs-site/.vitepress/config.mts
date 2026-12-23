import { defineConfig } from 'vitepress';

export default defineConfig({
  base: '/docs-site/',
  lang: 'zh-CN',
  title: 'AI Dev Factory Docs',
  description: 'AI-native 多agent项目开发闭环的文档生命周期与控制面说明',
  themeConfig: {
    nav: [
      { text: '总览', link: '/' },
      { text: '使用指南', link: '/guide/' },
      { text: '架构方案', link: '/architecture/v021-project-ide' },
      { text: '生命周期', link: '/lifecycle/' },
    ],
    sidebar: {
      '/architecture/': [
        { text: 'v0.21 Project IDE 方案', link: '/architecture/v021-project-ide' },
        { text: 'v0.22 项目Chat+上传+Git', link: '/architecture/v022-project-chat-uploads-git' },
        { text: 'v0.23 账号+项目Agent团队', link: '/architecture/v023-account-project-agent-teams' },
      ],
      '/guide/': [
        { text: '上手与功能地图', link: '/guide/' },
        { text: '逐页点击开发 AI Dev Factory', link: '/guide/walkthrough' },
      ],
      '/lifecycle/': [
        { text: '生命周期总览', link: '/lifecycle/' },
        {
          text: '00–08 阶段',
          items: [
            { text: '00 立项', link: '/lifecycle/00-initiation' },
            { text: '01 需求', link: '/lifecycle/01-requirements' },
            { text: '02 架构', link: '/lifecycle/02-architecture' },
            { text: '03 任务计划', link: '/lifecycle/03-task-plan' },
            { text: '04 开发', link: '/lifecycle/04-development' },
            { text: '05 测试', link: '/lifecycle/05-testing' },
            { text: '06 审查', link: '/lifecycle/06-review' },
            { text: '07 发布', link: '/lifecycle/07-release' },
            { text: '08 复盘/经验模板', link: '/lifecycle/08-retrospective' },
          ],
        },
      ],
    },
    outline: { level: [2, 3] },
    footer: {
      message: 'Hermes Projects+Kanban 仍是编排与人工闸门主事实源。',
      copyright: 'AI Dev Factory · v0.4.0-dev staging prototype',
    },
  },
});
