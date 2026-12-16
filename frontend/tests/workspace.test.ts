import test from "node:test";
import assert from "node:assert/strict";
import { actionFor, deployed, pages, parseRoute, relationTargetTableId, routeQuery, visibleRows, stageFacts } from "../src/workspace.ts";
import type { ProjectInitView, TableResponse } from "../src/types.ts";
import type { WorkspaceData, WorkspaceWork } from "../src/workspace-data.ts";

const data = { project_id: "p", work: [], deliveries: [], successors: [], blocks: [], deployments: [] } as unknown as WorkspaceData;
const config = { initialized: true, managed_pilot: true, versions: { v1: { status: "effective" } }, readiness: {problems:[]} } as unknown as ProjectInitView;
const work = {work_id:"main",status:"ready",kind:"delivery",version_id:"v1",required_role:"test",assignee:"B",title:"主验收"} as WorkspaceWork;
const state = (...items:WorkspaceWork[]) => actionFor(config, {...data,work:items},"v1");

test("未初始化、缺数据、已联测和已领取分别说明",()=>{
  const first = {...config,initialized:false,managed_pilot:false};
  assert.equal(actionFor(first,data,"v1").target,"topology");
  assert.match(actionFor(config,null,"v1").title,/核实/);
  assert.doesNotMatch(state().title,/已接手/);
  assert.match(state(work).title,/启动.*B/);
  assert.match(state({...work,status:"claimed"}).title,/B.*接手/);
  assert.doesNotMatch(state({...work,version_id:"v2"}).title,/启动.*B/);
  assert.doesNotMatch(state({...work,assignee:null}).title,/请启动/);
});
test("补证优先且保留主验收人，移交冲突不指派",()=>{
  const parent={...work,status:"waiting_answer"};
  const ask={...work,kind:"question",work_id:"q",parent_id:"main",required_role:"dev",assignee:"A"};
  assert.match(state(parent,ask).title,/启动.*A/);
  assert.match(state(parent,ask).reason,/B/);
  const conflict={...data,work:[work],deliveries:[{version_id:"v1",events:[{kind:"transfer",new_subject:"C"}]}]} as WorkspaceData;
  assert.match(actionFor(config,conflict,"v1").title,/核实/);
});
test("环境未恢复与产品否决不混淆",()=>{
  const blocked={...data,work:[work],blocks:[{version_id:"v1",status:"open",reason:"台架断电",recovery_owner:"C"}]} as WorkspaceData;
  assert.match(actionFor(config,blocked,"v1").title,/环境/);
  assert.match(actionFor(config,blocked,"v1").reason,/C/);
  const veto={...data,work:[work],deliveries:[{version_id:"v1",veto:{reason:"失败"},events:[]}]} as WorkspaceData;
  assert.doesNotMatch(actionFor(config,veto,"v1").title,/启动.*B/);
});
test("部署按目标回执，风险不改部署，回退不猜去向",()=>{
  const rc=[{target:"现场甲",kind:"deployed",version_id:"v1"},{target:"现场乙",kind:"deployed",version_id:"v2"},{target:"现场甲",kind:"risk",version_id:"v1"}] as WorkspaceData["deployments"];
  assert.equal(deployed(rc,"现场甲")?.version_id,"v1");
  assert.equal(deployed(rc,"现场丙"),null);
  assert.equal(deployed([...rc,{...rc[0],kind:"rolled_back"}],"现场甲"),null);
});
test("项目、表、行、版本链接完整往返",()=>{
  const parsed=parseRoute("?project=abc&table=abc-indep&row=001-AR&version=v1.0.1");
  assert.equal(parsed.page,"specs");
  assert.equal(parsed.row,"001-AR");
  assert.deepEqual(parseRoute(routeQuery(parsed)),parsed);
  assert.equal(parseRoute("?page=xx").page,"home");
  assert.equal(parseRoute("?project=abc&table=abc-ver&row=v1.0.1&version=v1.0.1").page,"home");
  assert.equal(parseRoute("?project=abc&page=bugs&filter=latest").page,"bugs");
});
test("原表按版本的关联筛选，未知表保留，缺灯不得显示通过",()=>{
  const ver = { id:"v1",values:{"p-v-bug":["b"],"p-v-found":["c"],"p-v-runs":["r"],"p-v-stage-plan":"done"} };
  const table = (id:string,rows:unknown[])=>({ table:{id}, rows }) as TableResponse;
  const bugs=table("p-bug",[{id:"a"},{id:"b"},{id:"c"}]);
  assert.deepEqual(visibleRows(bugs,ver,null).map(r=>r.id),["b","c"]);
  const runs=table("p-run",[{id:"r",values:{"p-r-case":["x"]}}]);
  assert.deepEqual(visibleRows(table("p-case",[{id:"x"},{id:"y"}]),ver,runs).map(r=>r.id),["x"]);
  assert.equal(visibleRows(table("other",[{id:1}]),ver,null).length,1);
  assert.equal(stageFacts(ver)[0].label,"版本需求设计");
  assert.equal(stageFacts(ver)[1].state,"unknown");
});
test("开发旧首项不遮盖封版后的主验收和补证",()=>{
  const old = {...work,work_id:"old",required_role:"dev",assignee:"A"};
  const sealed = {...data,work:[old,work],deliveries:[{version_id:"v1",work_id:"main",events:[]}]} as WorkspaceData;
  assert.match(actionFor(config,sealed,"v1").title,/启动.*B/);
  assert.match(actionFor(config,{...sealed,work:[old,{...work,status:"claimed"}]},"v1").title,/B.*接手/);
  const request={...old,work_id:"question",kind:"question",parent_id:"main"};
  assert.match(actionFor(config,{...sealed,work:[old,work,request]},"v1").title,/启动.*A.*补证/);
});
test("范围冲突只提示仍在承接中的后继，不覆盖原版否决和已复验事实",()=>{
  const successor = {version_id:"v1",successor_version_id:"v2",scope_conflict:true,status:"bound"};
  const source = {...data,deliveries:[{version_id:"v1",events:[],veto:{reason:"已确认"}}],successors:[successor]} as WorkspaceData;
  assert.match(actionFor(config,source,"v1").title,/产品缺陷/);
  assert.match(actionFor(config,source,"v2").title,/范围冲突待核实/);
  assert.doesNotMatch(actionFor(config,{...source,successors:[{...source.successors[0],status:"verified"}]},"v2").title,/范围/);
});


test("v1.18 首页为版本管理表而非一屏工作台", () => {
  assert.equal(pages.home, "版本管理");
  assert.equal(pages.topology, "项目拓扑");
});


test("v1.19.1 关联目标表按 relation field options 解析", () => {
  const field = {
    id: "tf-v-indep", name: "独立需求", type: "relation", order: 1, visible: 1,
    options: { table_id: "tf-indep", display_field: "tf-i-clause" },
  } as const;
  assert.equal(relationTargetTableId(field as never), "tf-indep");
  assert.equal(relationTargetTableId({ ...field, options: null } as never), null);
});
