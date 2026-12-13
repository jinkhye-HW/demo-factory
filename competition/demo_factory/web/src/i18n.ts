// UI language: Chinese by default (the judges read Chinese), English on request. Switching reloads the page.
// Chinese is written as product copy, not word-for-word: keys are the English strings, {x} are filled in.
export type Lang = 'zh' | 'en'
export const lang: Lang = localStorage.getItem('df.lang') === 'en' ? 'en' : 'zh'
document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en'
export const setLang = (l: Lang) => { localStorage.setItem('df.lang', l); location.reload() }

const ZH: Record<string, string> = {
  // shell
  'New demo': '新建演示', 'Your demos': '我的演示', 'Nothing yet. Your demos will collect here.': '还没有演示，生成后会出现在这里。',
  'Researching…': '调研中…', 'Stopped': '已中断', 'Agreeing the demo': '确认演示范围中',
  'just now': '刚刚', '{n} min ago': '{n} 分钟前', '{n} h ago': '{n} 小时前', '{n} d ago': '{n} 天前',
  'Hide sidebar': '收起侧栏', 'Show sidebar': '展开侧栏', 'Delete {c}': '删除 {c}', "Can't delete while it is building": '生成中，暂时不能删除',
  'Delete "{c} - {t}"? Its versions and its Agent Studio workflows go too. This cannot be undone.': '确定删除「{c} - {t}」？所有版本和对应的 Agent Studio 工作流会一并删除，且无法恢复。',
  'Brief': '客户概况', 'Ideas': '场景建议', 'Story': '故事线', 'Demo': '演示', 'Writing the plan…': '正在编写故事线…',
  'All six points agreed': '六项要点均已确认',
  // home
  'What do you want to <em>demo</em>?': '这次想<em>演示</em>什么？',
  'Tell us about the customer and what they need. Meeting notes work too, just paste them in.': '介绍一下客户和需求。会议纪要也可以，直接粘贴进来。',
  "e.g. CIMB's SME team wants loan officers to check application documents faster, in English and Bahasa": '例如：CIMB 中小企业部希望信贷员更快完成申请材料审核，界面需支持英文和马来文',
  'to start': '开始', 'Start': '开始', 'Starting…': '正在开始…',
  // chat
  'Demo Factory': '演示工厂', 'You': '我', 'Customer logo': '客户 Logo', '{n} sources': '{n} 个来源',
  'Change the story, e.g. make the hero a bigger loan': '修改故事线，例如：把主角案例换成金额更大的贷款',
  'Ask for a change': '说说想改哪里', 'Or type your own answer': '也可以直接输入你的回答', 'Or describe your own use case': '或者描述你想做的场景', 'Working…': '处理中…',
  'Skip, use your best guess': '跳过，按最合理的情况来', 'Try again': '重试', 'v{n} is ready.': 'v{n} 已生成。', 'Changed: ': '已修改：',
  "Add the customer's logo": '添加客户 Logo', 'Send': '发送', 'Message': '消息', 'Conversation': '对话',
  'Reading your notes': '阅读笔记', 'Searching the web': '联网检索', 'Writing the brief': '撰写客户概况',
  'Searching their priorities': '检索客户重点方向', 'Weighing use cases': '评估候选场景',
  // brief
  'Customer brief': '客户概况', 'Research did not finish.': '调研未完成。', 'Looking them up…': '正在检索客户信息…',
  'What we found': '调研发现', 'From the meeting': '会议要点', 'No use case chosen yet.': '尚未确定场景。', 'Constraints': '约束条件',
  'We assumed': '我们的假设', 'Still to confirm': '待确认', 'Asked in the chat': '已在对话中提问', 'Wrong? Say so in the chat.': '有不对的地方，直接在对话里告诉我。',
  'Sources ({n})': '来源（{n}）',
  'Customer unit': '客户部门', 'Users': '使用人员', 'Task': '任务', 'Input': '输入', 'Output': '输出', 'Lead with': '开场展示',
  // ideas
  'Suggested use cases': '推荐场景',
  'Chosen from {n} candidates for how much work they take off people, how well an agent fits, and what their own sources show.': '从 {n} 个候选场景中选出，看三点：能省多少人工、是否适合智能体、客户公开资料能否佐证。',
  'How these were found': '筛选依据', '{q} searches · {s} sources read · {o} options weighed': '检索 {q} 次 · 阅读 {s} 个来源 · 比较 {o} 个方案',
  'Evidence': '证据', 'Idea {n}': '场景 {n}', 'Also read, nothing used:': '也看过但未采用：', 'Ruled out': '已排除', 'Searched for': '检索词：',
  'Chosen': '已选', 'Best fit': '最匹配', 'Seen in sources': '有资料佐证', 'To confirm with them': '待与客户确认', 'Use this': '就选这个',
  'Something else in mind?': '有别的想法？', 'Describe it in the chat': '在对话里描述',
  // story
  'Demo story': '演示故事线', 'Build this': '开始生成', 'Change something': '修改', 'Updating the story…': '正在更新故事线…',
  'The case the demo follows': '演示主线案例', 'AI found {a} of {b}': 'AI 找出 {a}/{b} 个问题', ' after one fix': '（修正一次后）',
  'Hidden in its data': '数据中预埋的问题', 'Tested on Agent Studio when you build: the AI must find each one.': '生成时会在 Agent Studio 中实测：AI 必须逐一找出。',
  'Scenes': '演示步骤', 'AI step': 'AI 步骤', 'Ends with: ': '结尾：', 'Sample documents': '示例文档', 'View': '查看', 'Written at build': '生成时撰写',
  'Runs in Agent Studio': '在 Agent Studio 中运行', 'Live in {s}': '已发布到 {s}', 'Test run failed': '试运行失败',
  'Sample data': '示例数据', 'Language': '语言', 'Not included': '不包含',
  // build
  'Changing': '修改中', 'Building': '生成中', 'Making v{n}': '正在生成 v{n}', '{t} for {c}': '{c} · {t}',
  'Writing sample documents': '撰写示例文档', 'Setting up Agent Studio': '配置 Agent Studio 工作流', 'Fixing the AI': '修正 AI 工作流',
  'Testing the story': '验证故事线', 'Designing the look': '设计界面', 'Building and testing': '构建与测试', 'Final check': '最终检查',
  'Writing the app': '编写应用', 'Checking it': '检查', 'Fixing it': '修复',
  'Starting the builder': '启动构建智能体', 'Walking the story again in Chrome': '在 Chrome 中重新走一遍故事线',
  'Layout, brand, type and the key moment, for this customer': '为该客户确定布局、品牌、字体和关键画面', 'Every script must load without errors': '所有脚本须无报错加载',
  'Story walks with no errors': '故事线走查无报错',
  'usually 20-40 s': '通常 20–40 秒', 'usually 10-30 s': '通常 10–30 秒', 'usually 1-2 min': '通常 1–2 分钟', 'usually 30-60 s': '通常 30–60 秒', 'usually 4-8 min': '通常 4–8 分钟',
  // demo bar
  'Version': '版本', 'Compare': '对比', 'See the story': '查看故事线', 'Story tested · {a} of {b} found': '故事线已验证 · 找出 {a}/{b}',
  'What it takes to run this on-prem': '本地部署需要多少算力', 'On-prem · {n} × {c}': '本地部署 · {n} × {c}', 'Size it for on-prem': '估算本地部署', 'On-prem': '本地部署',
  'Video': '视频', 'Make video': '生成视频', 'Copy share link': '复制分享链接', 'Link copied': '已复制链接', 'Full screen': '全屏',
  // on-prem
  'To run this demo on-prem at {c}': '在 {c} 本地运行此演示', '{n} {s} server': '{n} 台 {s} 服务器', '{n} {s} servers': '{n} 台 {s} 服务器',
  '{p}% spare at the busiest hour': '高峰时段余量 {p}%', 'misses the TTFT / TPOT SLO (closest tested)': '未满足 TTFT / TPOT SLO（取最接近的实测配置）',
  'Working it out…': '计算中…', 'Measuring the demo in Agent Studio…': '正在 Agent Studio 中实测演示…', 'Measure the demo again': '重新实测',
  'NPU card': 'NPU', '{n} card': '{n} 张卡', '{n} cards': '{n} 张卡', 'not tested': '无实测数据',
  'Cases per day': '每日案件数', 'cases a day': '件/天', 'Share in the busiest hour': '高峰时段占比', '% in the busiest hour': '% 集中在高峰时段', 'Model': '模型',
  'Who waits for the answer': '谁在等结果', 'Customer': '客户', 'Staff': '员工', 'Overnight': '夜间批处理', 'Custom': '自定义', 'no SLO': '无 SLO', 'no TTFT / TPOT SLO': '无 TTFT / TPOT SLO',
  'Set your own limits': '自定义时延要求', '{w} waiting: first word {l}': '{w}等待：首字 {l}',
  'First word ≤': '首字 ≤', 's, then ≤': '秒，之后 ≤', 'ms a token': '毫秒/token',
  'How the answer is reached': '推算过程', '1 · From the demo': '1 · 来自演示', 'LLM calls / case': '次 LLM 调用 / 件', '{n} AI steps': '{n} 个 AI 步骤',
  'measured in Agent Studio': 'Agent Studio 实测', '2 · Busiest hour': '2 · 高峰时段', 'LLM calls': '次 LLM 调用', 'each ≤ {k} tokens in': '每次输入 ≤ {k} tokens',
  '3 · Cards': '3 · NPU 卡数', 'Full server': '整机（8 卡）',
  'Cards come 8 to a server': '按整机 8 卡配置', 'The larger need wins': '取 VRAM 与 Throughput 中的较大值',
  'How we worked this out': '计算过程', 'formulas and Huawei test results': '公式与华为实测数据',
  'Key figures': '关键指标', 'Minimum VRAM': '最低显存', 'weights {w} · KV Cache {kv} · runtime {rt} GB': '权重 {w} · KV Cache {kv} · runtime {rt} GB',
  '≥ {n} × {g} GB cards': '≥ {n} 张 {g} GB 卡', 'Requests at once': '并发请求', '+{h}% for bursts': '含 {h}% burst 余量', 'context {c} each': '上下文 {c}', 'First token (TTFT)': '首字时延 TTFT', 'limit {l}': '要求 ≤ {l}', 'Huawei test': '华为实测',
  'Per token (TPOT)': '每 token 时延 TPOT', 'per {n} cards': '每 {n} 卡', 'need {q}': '需求 {q}',
  // video
  'Demo video': '演示视频', 'v{n} · captioned walkthrough of the story': 'v{n} · 带字幕的故事线讲解', 'Download MP4': '下载 MP4',
  'Record again': '重新录制', 'Record video': '录制视频', 'Recording… {s} s': '录制中… {s} 秒', 'Recording failed: ': '录制失败：',
  'Made from v{a}. Record again for v{b}.': '这是 v{a} 的视频，重新录制可更新到 v{b}。',
  'Chrome is walking the story. Usually 1–3 minutes.': '正在 Chrome 中走一遍故事线，通常需要 1–3 分钟。', 'Not recorded yet': '还没有录制',
  'Skipped in the walk: ': '录制时跳过：',
}

export function t(en: string, v: Record<string, string | number> = {}): string {
  const s = lang === 'zh' ? ZH[en] ?? en : en
  return s.replace(/\{(\w+)\}/g, (m, k) => k in v ? String(v[k]) : m)
}

// Server progress lines carry numbers and file names: translate them by pattern (exact lines go through t()).
const LINES: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^(\d+) of (\d+) documents ready$/, m => `${m[1]}/${m[2]} 份文档已就绪`],
  [/^(\d+) of (\d+) workflows ready in (.+)$/, m => `${m[1]}/${m[2]} 个工作流已发布到 ${m[3]}`],
  [/^(\d+) of (\d+) workflows$/, m => `${m[1]}/${m[2]} 个工作流`],
  [/^AI found (\d+) of (\d+) planted problems( after one fix)?$/, m => `AI 找出 ${m[1]}/${m[2]} 个预埋问题${m[3] ? '（修正一次后）' : ''}`],
  [/^Missed (\d+) of (\d+), fixing$/, m => `漏掉 ${m[1]}/${m[2]} 个，正在修正`],
  [/^Hero: (.+)$/, m => `主线案例：${m[1]}`],
  [/^(\d+) KB, story walked (\d+) times?$/, m => `${m[1]} KB，故事线走查 ${m[2]} 次`],
  [/^([\d.]+) KB written$/, m => `已写入 ${m[1]} KB`],
  [/^Wrote (.+)$/, m => `写入 ${m[1]}`],
  [/^Fixed (.+)$/, m => `修改 ${m[1]}`],
  [/^Looked at screenshot (.+)$/, m => `查看截图 ${m[1]}`],
  [/^Walked the story in Chrome: (found errors|no errors)(?:; design review: (ready|changes needed))?$/,
    m => `在 Chrome 中走查故事线：${m[1] === 'no errors' ? '无错误' : '发现错误'}${m[2] ? `；设计评审：${m[2] === 'ready' ? '通过' : '需修改'}` : ''}`],
  [/^Story check could not run$/, () => '故事线检查未能运行'],
  [/^Found a problem; the builder is fixing it$/, () => '发现问题，构建智能体正在修复'],
]
export function tl(line: string): string {
  if (lang !== 'zh') return line
  for (const [re, f] of LINES) { const m = line.match(re); if (m) return f(m) }
  return t(line)
}
