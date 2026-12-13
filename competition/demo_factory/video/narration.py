"""Chinese voice-over for the Demo Factory video, one entry per scene, in order. Plain description of what is on screen,
no sales talk (same style and voice as the Meeting Copilot video). make_video.py speaks each line (edge-tts) and burns it in as subtitles."""

VOICE, RATE = "zh-CN-YunyangNeural", "+0%"

SCENES = [
    ("intro", "演示工厂，基于 openJiuwen 智能体平台。演示场景：和 RHB 银行中小企业融资部开完会，下次见面要带一个演示。"),
    ("notes", "会后，把会议纪要直接贴进来。"),
    ("research", "演示工厂先联网检索这家银行，结合纪要整理出客户概况，每条调研发现都附来源。"),
    ("ideas", "纪要里没有说具体做什么，于是给出三个候选场景，每个都有客户的公开资料佐证。"),
    ("story", "选第一个：SME 融资材料预审。只问两个还没定下来的问题，然后写出演示故事线。"),
    ("story2", "故事线围绕一笔申请展开，数据里预埋了问题：营收对不上流水，董事姓名不一致，流水不满 6 个月。下面是演示步骤和要生成的示例文档。"),
    ("build", "确认后开始生成。先写示例文档，在 Agent Studio 搭好工作流，再用这笔申请实测，AI 必须找出预埋的问题。之后由构建智能体写应用，并在浏览器里逐步走查。全程约 12 分钟。"),
    ("app1", "生成的应用可以直接操作。分析员打开这笔申请，SSM 资料、银行流水、经审计财报，都是生成的示例文档。"),
    ("app2", "运行核验。规则先比数字：财报营收比流水入账多 33%；董事姓名和 SSM 不一致；流水只有 4 个月。下面是模型给出的说明。"),
    ("app3", "发出补件要求，回到列表，批量核验当天所有申请。"),
    ("studio", "应用里的 AI 步骤，是 Agent Studio 里真实发布的工作流。大模型负责读材料；金额、期数、姓名这些硬规则，交给代码节点判断，结果以代码为准。"),
    ("onprem", "如果要在客户本地部署，需要多少昇腾卡？按这些工作流实测的 token 用量，结合华为实测性能，算出 VRAM、Concurrency、TTFT 和 TPOT。时延要求收紧，卡数随之变化。"),
    ("video", "最后，一键录制带字幕的演示视频，可以直接下载分享。"),
    ("arch", "整体架构：演示工厂用 openJiuwen SDK 调用 DeepSeek-V4.1-Flash，完成调研、场景和故事线；AI 步骤自动发布为 Agent Studio 工作流；构建智能体写出应用，并在 Chrome 里逐步走查。"),
    ("outro", "从会议纪要，到可运行的演示。演示工厂。"),
]
