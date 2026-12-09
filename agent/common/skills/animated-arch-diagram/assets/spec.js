// 図の中身。書き換えるのはこのファイルだけ。書式は SKILL.md の「spec の書き方」
// 見本: dotfiles の sec load が、SOPS + age の暗号化リポジトリから環境変数を作るまで
// window.SPECS に名前で登録する。index.html の data-spec の名前と合わせる
window.SPECS = window.SPECS || {};
window.SPECS.diagram = {
  title: 'sec load の仕組み',
  subtitle: 'SOPS + age の暗号化ファイルから、シェルの環境変数を作るまで',
  grid: [3, 2], // 列数, 行数 (col / row は 0 始まり、小数も可)

  // 並び順 = 登場順
  nodes: [
    { id: 'user', label: 'あなた / AI', sub: 'sec load', color: '#3b8fd9', col: 0, row: 0 },
    { id: 'cli', label: 'sec', sub: 'bin/sec', color: '#2a9467', col: 1, row: 0 },
    { id: 'sops', label: 'sops + age', sub: 'keys.txt', color: '#a066d3', col: 2, row: 0 },
    { id: 'repo', label: 'secrets repo', sub: 'cli.env (暗号化)', color: '#a066d3', col: 2, row: 1 },
    { id: 'file', label: '.secrets', sub: '~/.config', color: '#2a9467', col: 1, row: 1 },
    { id: 'shell', label: 'シェル', sub: 'bash / zsh', color: '#3b8fd9', col: 0, row: 1 },
  ],

  edges: [
    { from: 'user', to: 'cli' },
    { from: 'cli', to: 'repo', dashed: true },
    { from: 'repo', to: 'sops' },
    { from: 'sops', to: 'cli' },
    { from: 'cli', to: 'file' },
    { from: 'file', to: 'shell' },
  ],

  // 1 ステップ = 1 つの出来事。flow の区間を札 (token) が順に運ぶ
  steps: [
    { kicker: 'LOAD', caption: 'sec load を実行する', flow: [['user', 'cli']], token: 'load' },
    {
      kicker: 'PULL',
      caption: 'git pull で暗号化リポジトリを最新にする',
      flow: [['cli', 'repo']],
      token: '同期',
      note: { node: 'repo', lines: ['ロック解除待ちは不要', '変更履歴は Git に残る'] },
    },
    {
      kicker: 'DECRYPT',
      caption: 'マシンの age 鍵で cli.env の値を復号する',
      flow: [['repo', 'sops'], ['sops', 'cli']],
      token: '復号',
      note: { node: 'cli', lines: ['API_TOKEN', 'SERVICE_KEY'] },
    },
    {
      kicker: 'WRITE',
      caption: '1 行ずつ export にして、権限 600 で書き出す',
      flow: [['cli', 'file']],
      token: 'export',
      note: { node: 'file', side: 'above', lines: ["export API_TOKEN='…'", "export SERVICE_KEY='…'"] },
    },
    { kicker: 'SOURCE', caption: 'シェルが起動時に読み込む', flow: [['file', 'shell']], token: '環境変数' },
  ],

  outro: { kicker: 'DONE', caption: '消した secret は、次の load で手元からも消える' },
};
