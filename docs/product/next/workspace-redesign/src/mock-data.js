window.TF_MOCK = {
 "meta": {
  "demo": true,
  "project": "tableflow",
  "generatedFrom": "协调端 v1.11.1 看板，2026-12-16",
  "latestRelease": "v1.7.1",
  "coordinator": "1.11.1"
 },
 "projects": [
  {
   "id": "aibench",
   "name": "AIBench"
  },
  {
   "id": "cnc_nexus",
   "name": "cnc_nexus"
  },
  {
   "id": "fd_system",
   "name": "fd_system"
  },
  {
   "id": "im_kg_desktop",
   "name": "IM-KG Desktop"
  },
  {
   "id": "im_kg_tools",
   "name": "IM-KG-Tools"
  },
  {
   "id": "jishu_cloud",
   "name": "jishu_cloud"
  },
  {
   "id": "jishu_edge",
   "name": "jishu_edge"
  },
  {
   "id": "plc_gen",
   "name": "PLC_gen"
  },
  {
   "id": "screenpilot",
   "name": "dsh-screenpilot"
  },
  {
   "id": "tableflow",
   "name": "tableflow"
  }
 ],
 "site": {
  "target": "本机 · 117",
  "deployed": "未核实",
  "deployedNote": "缺少目标环境部署回执",
  "latestRelease": "v1.7.1",
  "coordinator": "1.11.1"
 },
 "init": {
  "initialized": true,
  "configRevision": 3,
  "managedPilot": false,
  "device": {
   "name": "本机 · 117",
   "platform": "Ubuntu",
   "entry": "dsh 终端"
  },
  "agents": [
   {
    "id": "agent-a-dev",
    "name": "A",
    "role": "开发",
    "entry": "dsh 终端",
    "verified": true
   },
   {
    "id": "agent-b-test",
    "name": "B",
    "role": "验收",
    "entry": "dsh 终端",
    "verified": true
   }
  ],
  "defaults": {
   "dev": {
    "agent": "agent-a-dev",
    "entry": "dsh 终端"
   },
   "test": {
    "agent": "agent-b-test",
    "entry": "dsh 终端"
   }
  },
  "isolation": [
   {
    "item": "凭据",
    "state": "已核验",
    "note": "独立 API key"
   },
   {
    "item": "进程",
    "state": "共用",
    "note": "同一 DSH 进程"
   },
   {
    "item": "数据",
    "state": "已核验",
    "note": "独立数据卷"
   }
  ],
  "drill": {
   "state": "已完成",
   "text": "A → B，12-15 10:02 回执已确认"
  },
  "versions": {
   "v1.12.0": {
    "status": "已生效",
    "revision": 2,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.11.1": {
    "status": "已生效",
    "revision": 2,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.11.0": {
    "status": "已生效",
    "revision": 1,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.10.0": {
    "status": "已生效",
    "revision": 1,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.9.0": {
    "status": "已生效",
    "revision": 1,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.8.0": {
    "status": "已生效",
    "revision": 1,
    "source": "沿用项目默认分工",
    "problems": []
   },
   "v1.7.1": {
    "status": "已生效",
    "revision": 1,
    "source": "沿用项目默认分工",
    "problems": []
   }
  }
 },
 "versions": [
  {
   "id": "v1.12.0",
   "status": "planned",
   "condition": false,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "todo",
    "dev-accept": "todo",
    "test": "todo",
    "test-accept": "todo"
   },
   "owner": "agent-a-dev",
   "note": "077 全站工作台与责任追踪，首屏初始化、交付与验收追踪、六表查证。",
   "testVersion": "",
   "specs": {
    "done": 0,
    "total": 1,
    "ids": [
     "077-AR"
    ]
   },
   "deps": {
    "ids": [
     "DEP-19-BR"
    ],
    "done": 0,
    "total": 1
   },
   "cases": {
    "total": 9,
    "done": 0,
    "ids": [
     "077-US1-AS1",
     "077-US1-AS2",
     "077-US1-AS3",
     "077-US2-AS1",
     "077-US2-AS2",
     "077-US2-AS3",
     "077-US3-AS1",
     "077-US3-AS2",
     "077-US3-AS3"
    ]
   },
   "known": {
    "ids": [],
    "fixed": 0,
    "total": 0
   },
   "found": {
    "ids": [],
    "count": 0
   },
   "next": {
    "tone": "action",
    "title": "请启动开发 Agent A",
    "reason": "版本初始化已生效，开发（第 3 灯）尚未开始。",
    "receipt": "12-16 10:12 创建开发工作 · agent-a-dev",
    "owner": "agent-a-dev"
   },
   "seal": {
    "sealed": false,
    "reason": "第 4 灯（开发验收）完成后生成封版来源；本版尚未封版。"
   },
   "acceptance": {
    "state": "todo",
    "summary": "尚未开始",
    "detail": "第 4 灯封版后，由 B 从成品真实入口独立验收。",
    "records": []
   }
  },
  {
   "id": "v1.11.1",
   "status": "planned",
   "condition": true,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "done"
   },
   "owner": "agent-a-dev",
   "note": "修复版：解决全部未关闭缺陷 BUG-105、BUG-106、BUG-v1.9.0-01；修复 tf_journey show 对 HTTP 200 裸载荷的误判，补齐 075/076 六种读取回归与 073 复验。",
   "testVersion": "v1.11.1test",
   "specs": {
    "done": 0,
    "total": 0,
    "ids": []
   },
   "deps": {
    "ids": [],
    "done": 0,
    "total": 0
   },
   "cases": {
    "total": 8,
    "done": 8,
    "ids": [
     "073-US1-AS1",
     "073-US1-AS2",
     "073-US1-AS3",
     "073-US2-AS1",
     "073-US2-AS2",
     "073-US2-AS3",
     "075-US2-AS1",
     "BUG106-SHOW6"
    ]
   },
   "known": {
    "ids": [
     "BUG-105",
     "BUG-106",
     "BUG-v1.9.0-01"
    ],
    "fixed": 3,
    "total": 3
   },
   "found": {
    "ids": [],
    "count": 0
   },
   "next": {
    "tone": "decide",
    "title": "可发布，等待产品决定",
    "reason": "六节点全部完成，本版发现为 0；发布状态仍为计划中。",
    "receipt": "12-15 17:50 测试验收完成 · agent-b-test"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.11.1",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.11.0",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "pass",
    "summary": "8 / 8 通过 · 本版发现 0",
    "detail": "6 节点全部完成，发布条件成立。",
    "records": [
     {
      "case": "073-US1-AS1",
      "result": "pass",
      "evidence": "release/v1.11.1/acceptance-073.out"
     },
     {
      "case": "075-US2-AS1",
      "result": "pass",
      "evidence": "release/v1.11.1/acceptance-075.out"
     },
     {
      "case": "BUG106-SHOW6",
      "result": "pass",
      "evidence": "release/v1.11.1/acceptance-bug106.out"
     }
    ]
   }
  },
  {
   "id": "v1.11.0",
   "status": "planned",
   "condition": false,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "done"
   },
   "owner": "agent-a-dev",
   "note": "076 后继承接与零传话复验",
   "testVersion": "v1.11.0test",
   "specs": {
    "done": 1,
    "total": 1,
    "ids": [
     "076-AR"
    ]
   },
   "deps": {
    "ids": [
     "DEP-18-BR"
    ],
    "done": 1,
    "total": 1
   },
   "cases": {
    "total": 6,
    "done": 6,
    "ids": [
     "076-US1-AS1",
     "076-US1-AS2",
     "076-US1-AS3",
     "076-US2-AS1",
     "076-US2-AS2",
     "076-US2-AS3"
    ]
   },
   "known": {
    "ids": [],
    "fixed": 0,
    "total": 0
   },
   "found": {
    "ids": [
     "BUG-106"
    ],
    "count": 1
   },
   "next": {
    "tone": "fail",
    "title": "已确认缺陷，本版不发布",
    "reason": "BUG-106 由后继 v1.11.1 承接修复，原版保持否决。",
    "receipt": "12-15 09:32 确认缺陷 · agent-b-test"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.11.0",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.10.0",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "found",
    "summary": "6 / 6 通过 · 本版发现 1",
    "detail": "确认 BUG-106，原版保持否决。",
    "records": [
     {
      "case": "076-US1-AS1",
      "result": "pass",
      "evidence": "release/v1.11.0/acceptance-076.out"
     },
     {
      "case": "076-US2-AS2",
      "result": "pass",
      "evidence": "release/v1.11.0/acceptance-076.out"
     },
     {
      "case": "回归检查",
      "result": "fail",
      "evidence": "BUG-106：tf_journey show 读取成功却报 failed"
     }
    ]
   }
  },
  {
   "id": "v1.10.0",
   "status": "planned",
   "condition": false,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "done"
   },
   "owner": "agent-a-dev",
   "note": "075 同机独立用户实测与反例",
   "testVersion": "v1.10.0test",
   "specs": {
    "done": 1,
    "total": 1,
    "ids": [
     "075-AR"
    ]
   },
   "deps": {
    "ids": [
     "DEP-17-BR"
    ],
    "done": 1,
    "total": 1
   },
   "cases": {
    "total": 6,
    "done": 6,
    "ids": [
     "075-US1-AS1",
     "075-US1-AS2",
     "075-US1-AS3",
     "075-US2-AS1",
     "075-US2-AS2",
     "075-US2-AS3"
    ]
   },
   "known": {
    "ids": [],
    "fixed": 0,
    "total": 0
   },
   "found": {
    "ids": [
     "BUG-105"
    ],
    "count": 1
   },
   "next": {
    "tone": "fail",
    "title": "已确认缺陷，本版不发布",
    "reason": "BUG-105 由后继 v1.11.1 承接修复，原版保持否决。",
    "receipt": "12-14 16:08 确认缺陷 · agent-b-test"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.10.0",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.9.0",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "found",
    "summary": "6 / 6 通过 · 本版发现 1",
    "detail": "确认 BUG-105，原版保持否决。",
    "records": [
     {
      "case": "075-US1-AS1",
      "result": "pass",
      "evidence": "release/v1.10.0/acceptance-075.out"
     },
     {
      "case": "075-US2-AS3",
      "result": "pass",
      "evidence": "release/v1.10.0/acceptance-075.out"
     },
     {
      "case": "回归检查",
      "result": "fail",
      "evidence": "BUG-105：200 裸载荷被判为失败"
     }
    ]
   }
  },
  {
   "id": "v1.9.0",
   "status": "planned",
   "condition": false,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "failed"
   },
   "owner": "agent-a-dev",
   "note": "新增 073-AR 第四灯一次封版与交付凭证 + 配套 DEP-15-BR 第四灯封版与开发责任收口（单线基线、一次封版、冻结清单与唯一验收待办；兼容新增入口，旧项目判定不变）。",
   "testVersion": "v1.9.0test",
   "specs": {
    "done": 1,
    "total": 1,
    "ids": [
     "073-AR"
    ]
   },
   "deps": {
    "ids": [
     "DEP-15-BR"
    ],
    "done": 1,
    "total": 1
   },
   "cases": {
    "total": 6,
    "done": 6,
    "ids": [
     "073-US1-AS1",
     "073-US1-AS2",
     "073-US1-AS3",
     "073-US2-AS1",
     "073-US2-AS2",
     "073-US2-AS3"
    ]
   },
   "known": {
    "ids": [],
    "fixed": 0,
    "total": 0
   },
   "found": {
    "ids": [
     "BUG-104",
     "BUG-v1.9.0-01"
    ],
    "count": 2
   },
   "next": {
    "tone": "fail",
    "title": "测试验收失败，本版不发布",
    "reason": "BUG-104 由后继 v1.10.0 修复；BUG-v1.9.0-01 待 v1.11.1 复验。",
    "receipt": "12-13 18:20 测试验收失败 · agent-b-test"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.9.0",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.8.0",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "fail",
    "summary": "6 / 6 已执行 · 测试验收失败",
    "detail": "确认 BUG-104 与 BUG-v1.9.0-01。",
    "records": [
     {
      "case": "073-US1-AS1",
      "result": "fail",
      "evidence": "缺构建回执等三条预检路径报 Method Not Allowed"
     },
     {
      "case": "073-US1-AS2",
      "result": "fail",
      "evidence": "无法从真实入口核对封版与待验任务"
     },
     {
      "case": "073-US2-AS1",
      "result": "fail",
      "evidence": "同 BUG-104"
     }
    ]
   }
  },
  {
   "id": "v1.8.0",
   "status": "planned",
   "condition": true,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "done"
   },
   "owner": "agent-a-dev",
   "note": "新增 071-AR 启动查待办与双向接续 + 配套 DEP-13-BR 启动发现、双向工作与 Skill 接入（持久收件、认领、咨询答复、恢复与回执；兼容新增入口，旧项目判定不变）。",
   "testVersion": "v1.8.0test",
   "specs": {
    "done": 1,
    "total": 1,
    "ids": [
     "071-AR"
    ]
   },
   "deps": {
    "ids": [
     "DEP-13-BR"
    ],
    "done": 1,
    "total": 1
   },
   "cases": {
    "total": 6,
    "done": 6,
    "ids": [
     "071-US1-AS1",
     "071-US1-AS2",
     "071-US1-AS3",
     "071-US2-AS1",
     "071-US2-AS2",
     "071-US2-AS3"
    ]
   },
   "known": {
    "ids": [],
    "fixed": 0,
    "total": 0
   },
   "found": {
    "ids": [],
    "count": 0
   },
   "next": {
    "tone": "decide",
    "title": "可发布，等待产品决定",
    "reason": "六节点全部完成，本版发现为 0；发布状态仍为计划中。",
    "receipt": "12-12 15:40 测试验收完成 · agent-b-test"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.8.0",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.7.1",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "pass",
    "summary": "6 / 6 通过 · 本版发现 0",
    "detail": "6 节点全部完成，发布条件成立。",
    "records": [
     {
      "case": "071-US1-AS1",
      "result": "pass",
      "evidence": "release/v1.8.0/acceptance-071.out"
     },
     {
      "case": "071-US2-AS3",
      "result": "pass",
      "evidence": "release/v1.8.0/acceptance-071.out"
     }
    ]
   }
  },
  {
   "id": "v1.7.1",
   "status": "released",
   "condition": true,
   "stages": {
    "plan": "done",
    "test-design": "done",
    "dev": "done",
    "dev-accept": "done",
    "test": "done",
    "test-accept": "done"
   },
   "owner": "agent-a-dev",
   "note": "修复版：初始化视图补齐设备↔Agent 与版本↔Agent 两张拓扑图（节点/连线、职责与入口状态、本地布局预览），修复 BUG-103。",
   "testVersion": "v1.7.1test",
   "specs": {
    "done": 0,
    "total": 0,
    "ids": []
   },
   "deps": {
    "ids": [],
    "done": 0,
    "total": 0
   },
   "cases": {
    "total": 1,
    "done": 1,
    "ids": [
     "BUG103-TOPO"
    ]
   },
   "known": {
    "ids": [
     "BUG-103"
    ],
    "fixed": 1,
    "total": 1
   },
   "found": {
    "ids": [],
    "count": 0
   },
   "next": {
    "tone": "done",
    "title": "已发布，暂无待接手工作",
    "reason": "发布状态为已发布，本版发现为 0。",
    "receipt": "12-11 11:05 发布完成"
   },
   "seal": {
    "sealed": true,
    "deliveryId": "D-v1.7.1",
    "sealedAt": "12-15 12:40",
    "baseline": "v1.7.0",
    "revision": "3 个提交 · 5 个文件",
    "contributors": "agent-a-dev",
    "digest": "sha256:9f2c41e0…",
    "manifest": "sha256:4d88a0c2…"
   },
   "acceptance": {
    "state": "pass",
    "summary": "1 / 1 通过 · 本版发现 0",
    "detail": "BUG-103 修复后六灯通过，已发布。",
    "records": [
     {
      "case": "BUG103-TOPO",
      "result": "pass",
      "evidence": "release/v1.7.1/acceptance-bug103.out"
     }
    ]
   }
  }
 ],
 "tables": {
  "specs": [
   {
    "id": "071-AR",
    "clause": "启动查待办与双向接续：每个 Agent 从固定项目与受限身份启动，无历史会话也能查询并领取唯一首项待办；工作、材料引用、检查点、问答与结果持久化，支持认领续期归还、咨询答复原责任续办、按操作号对账重试与失联恢复；撤权、超时或重派立即终止旧执行权并保留迟到补证路径。",
    "dir": "specs/071-work-inbox/",
    "acceptance": "accepted",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-AR",
    "clause": "第四灯一次封版与交付凭证：开发方独立完成前四灯，tf-dev-plan 记录默认线、实际基线与范围，第三灯确认实际修订、贡献者及差异；第四灯核对来源、开发自验、最终成品与测试方取用权后，在事务外完成构建归档，一次提交冻结版本委派与贡献主体、范围、依赖、用户承诺、验收下限、源码、构建输入、签名成品、配置契约与既有开发证据，并同时完成第四灯与唯一主验收待办；封版后所有写入口拒绝同号重建、改范围/配置/清单、退灯或二次签名，发布只能提升已验证的原成品；重试返回同一回执，验收人变更只追加移交记录。",
    "dir": "specs/073-sealed-delivery/",
    "acceptance": "accepted",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-AR",
    "clause": "同机独立用户实测与反例：B 基于用户可观察行为验证真实入口、逐次留证、报告阻塞并确认缺陷；确认即永久否决原版、登记缺陷并派修 A",
    "dir": "specs/075-user-journey/",
    "acceptance": "accepted",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-AR",
    "clause": "后继承接与零传话复验：确认缺陷时绑定同线首个可编辑后继，无则建修复草案；继承未发范围、原最低清单与原反例；后继独立复验后发布关闭",
    "dir": "specs/076-successor/",
    "acceptance": "accepted",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-AR",
    "clause": "全站工作台与责任追踪。首页可见初始化、下一责任和交付状态，追溯验收证据与后继，保留六表导航。",
    "dir": "specs/077-delivery-workspace/",
    "acceptance": "pending",
    "owner": "agent-a-dev"
   }
  ],
  "deps": [
   {
    "id": "DEP-13-BR",
    "clause": "启动发现、双向工作与 Skill 接入：按 070 已生效的版本委派和最新有效移交派工，首项只给本版主责，项目名册不直接产生待办；任务查询、有效领取、预期修订与回执可找回未决操作和检查点；角色技能增加按任务取参、受限动作、三态回读及无副作用预览，明示下一责任与等待原因；技能安装器在 tf-init 基础上增加独立的 tf-work，支持按需单装及脚本摘要清单。",
    "regress": "passed",
    "owner": "agent-a-dev"
   },
   {
    "id": "DEP-15-BR",
    "clause": "第四灯封版与开发责任收口：开发方独立完成前四灯；交付包含单线固定来源、冻结的最低用户清单、开发证据和可校验成品；封版只能一次，冻结范围、分工快照与开发贡献者，换验收人只追加移交；受管清单在出域前按增量原子纳入并核对，冻结后禁止修改；原项目保留旧写协议，通用写、导入、删除、回退或重签均不能覆盖已封版交付，合法测试事件仍可追加。",
    "regress": "passed",
    "owner": "agent-a-dev"
   },
   {
    "id": "DEP-17-BR",
    "clause": "DEP-17 单现场实测、证据判据与即时派修：每次用户旅程尝试独立追加、环境阻塞不记缺陷、确认缺陷即永久否决原版并唯一派修",
    "regress": "passed",
    "owner": "agent-a-dev"
   },
   {
    "id": "DEP-18-BR",
    "clause": "DEP-18 后继承接、范围继承与下版复验：同一确认提交保留原发现、否决和唯一派修，后继独立初始化与复验，已验证待发布与发布后关闭分开",
    "regress": "passed",
    "owner": "agent-a-dev"
   },
   {
    "id": "DEP-19-BR",
    "clause": "工作台统一导航与六表呈现，沿用四视角、筛选与统计，分隔封版与验收。",
    "regress": "todo",
    "owner": "agent-a-dev"
   }
  ],
  "bugs": [
   {
    "id": "BUG-103",
    "title": "1.7.0 初始化视图只有文字清单，没有设备↔Agent 与版本↔Agent 两张拓扑图",
    "status": "closed",
    "severity": "major",
    "found": [
     "v1.7.0"
    ],
    "fixed": [
     "v1.7.1"
    ],
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG-104",
    "title": "v1.9.0 部署镜像的交付封版接口被静态资源挂载遮蔽：073 六场景全部无法执行",
    "status": "closed",
    "severity": "blocker",
    "found": [
     "v1.9.0"
    ],
    "fixed": [
     "v1.10.0"
    ],
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG-105",
    "title": "v1.10.0 tf_journey show 读取成功却报 failed：target/checklist/journey 的 200 裸载荷被判为失败",
    "status": "closed",
    "severity": "major",
    "found": [
     "v1.10.0"
    ],
    "fixed": [
     "v1.11.1"
    ],
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG-106",
    "title": "v1.11.0 仍存在 BUG-105：tf_journey show 读取成功却报 failed（六种 --what）",
    "status": "closed",
    "severity": "major",
    "found": [
     "v1.11.0"
    ],
    "fixed": [
     "v1.11.1"
    ],
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG-v1.9.0-01",
    "title": "[v1.9.0] 执行结果未通过 · 6 项",
    "status": "closed",
    "severity": "major",
    "found": [
     "v1.9.0"
    ],
    "fixed": [
     "v1.11.1"
    ],
    "owner": "agent-b-test"
   }
  ],
  "cases": [
   {
    "id": "071-US1-AS1",
    "name": "B 自行查询可处理工作、运行要求及待恢复项，查询本身不占用任务（FR-001）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "071-US1-AS2",
    "name": "只有一方获得有效领取，另一方得到冲突和当前状态（FR-002）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "071-US1-AS3",
    "name": "自行取得目标、冻结材料引用、未完成项、允许动作及必要证据，A 无需在线（FR-003）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "071-US2-AS1",
    "name": "B 回到原工作和答复，原责任不变，不自动过灯，全程无人转述（FR-004）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "071-US2-AS2",
    "name": "只出现一条业务结果，同键改内容明确冲突（FR-005）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "071-US2-AS3",
    "name": "旧提交不能改变状态，新执行者能看到原检查点（FR-006）",
    "spec": [
     "071-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US1-AS1",
    "name": "第四灯不能完成，显示具体缺口，不创建验收任务（FR-001）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US1-AS2",
    "name": "封版、第四灯、唯一验收待办同时可见，新启动的 B 不靠用户提供版本或路径就能核对成品（FR-002）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US1-AS3",
    "name": "返回同一交付号和待办号，无第二份交付（FR-003）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US2-AS1",
    "name": "所有路径拒绝，原交付摘要保持不变（FR-004）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US2-AS2",
    "name": "原版内容、旧证据及作者保持不变（FR-005）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "073-US2-AS3",
    "name": "因摘要不同拒绝，必须交由新正式版本重新验收（FR-006）",
    "spec": [
     "073-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US1-AS1",
    "name": "用户旅程失败，内部通过不能点亮验收（FR-001）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US1-AS2",
    "name": "用户看到一条缺陷、正确关联与数量，登记成功和业务拒绝可区分（FR-002）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US1-AS3",
    "name": "缺少可信的本次证据，禁止通过，恢复现场后只重验原包（FR-003）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US2-AS1",
    "name": "独立结果可追溯，原清单保持不变（FR-004）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US2-AS2",
    "name": "明示恢复责任，保留原待验项，不记产品缺陷，模拟或跳过均不能通过第六灯（FR-005）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "075-US2-AS3",
    "name": "立即否决并生成唯一派修待办，A 重启即见复现步骤和原始证据，后续成功不能改判（FR-006）",
    "spec": [
     "075-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US1-AS1",
    "name": "已有的唯一派修任务指向自动建立的修复草案，原版保持否决，其他实测仍可继续（FR-001）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US1-AS2",
    "name": "继续原待验项，不产生修复版，未复验前仍不得放行（FR-002）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US1-AS3",
    "name": "指派到首个可编辑后继，审查所有已封受影响版本，不改其交付（FR-003）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US2-AS1",
    "name": "新版本标明带入的 X、Y、原最低清单和原始反例，不重复占首次需求（FR-004）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US2-AS2",
    "name": "自行取得新包、原反例和适用回归，实际重验通过后记录已验证，实际发布后关闭（FR-005）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "076-US2-AS3",
    "name": "保留原发布事实，追加当前风险、后继责任及后续回执（FR-006）",
    "spec": [
     "076-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US1-AS1",
    "name": "当前现场和未发成品分列，显示进行中工作和最早阻塞（FR-001）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US1-AS2",
    "name": "可见负责人、固定基线、实际修订、增量和成品摘要，不需要先建图（FR-002）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US1-AS3",
    "name": "提示从启动 B 变为启动 A，显示最近回执与原因，主验收责任仍属 B（FR-003）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US2-AS1",
    "name": "可以从用户操作追到发现项、修复责任及后继版本，再返回原位置（FR-004）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US2-AS2",
    "name": "状态有文字和焦点，窄屏有等价顺序列表，关键操作不只依靠悬停（FR-005）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US2-AS3",
    "name": "明确显示错误或历史缺证，保留导航能力，不能显示假绿或业务编辑控件（FR-006）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US3-AS1",
    "name": "首屏可见初始化、缺少的责任和下一步，能直接查看设备与 Agent、联测及隔离情况，仍可进入旧表（FR-007）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US3-AS2",
    "name": "两张拓扑可辨认默认和本版分工，演练回执独立显示，不把演练当成实际接手（FR-007）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "077-US3-AS3",
    "name": "原项目的记录、版本和筛选范围正确，另一项目不显示其数据（FR-006、FR-008）",
    "spec": [
     "077-AR"
    ],
    "priority": "P1",
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG103-TOPO",
    "name": "初始化视图以节点连线呈现设备↔Agent 与版本↔Agent 两张拓扑图",
    "spec": [],
    "priority": "P0",
    "owner": "agent-a-dev"
   },
   {
    "id": "BUG106-SHOW6",
    "name": "tf_journey show 六种读取对 HTTP 200 裸载荷均返回成功",
    "spec": [],
    "priority": "P1",
    "owner": "agent-b-test"
   }
  ]
 }
};
