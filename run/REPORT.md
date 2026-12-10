# 双面课发片流程补全与实测报告

分支：`gsb_solo_898_1`　工作台：`shadowfolio`（Python 3.11 标准库 + SQLite）

## 1. 交付方式选择

仓柜 `class-stock` 有 2 张 64×48 空白透明片，双箱课先东（30–40）后西（40–50），卡槽进片方向固定、轮用时不得为西箱另行翻装。

**本次选择：两箱按序轮用同一张片（`mode=rotate`），片 `common-lantern` 只印 `lantern`（`direction=paper`），耗片 1 张，余 1 张。**

依据：

- 灯笼的 `rim` 关于纸面轴 `axis=32` 严格左右对称（顶点 `(24,13)↔(40,13)`、`(21,23)↔(43,23)`、`(26,34)↔(38,34)` 等），`wick` 两顶点都在轴上；镜像前后笔边集完全相同，因此它是“两面均适用”的练习，东箱 front 与西箱 rear 看到的描线结果一致，无需翻装。
- 袖口 `sleeve`（`cuff`/`elbow`）偏离轴、镜像后方向改变，正是“一批袖口被描到另一侧”的敏感内容；本轮按题意不把袖口放进轮用片。专片方案（东箱灯笼+同向袖口、西箱袖口反向补偿）在代码与测试中同样支持，并在 `run/out/proof.json` 中作为对照证明其袖口动作朝向敏感。

实际保留练习：**灯笼（rim trace 闭合轮廓 + wick guide 中轴），东、西两箱领取到的 CSV 逐字节相同**；耗片：**1 张**（`sheet_usage: class-stock/dual-ticket amount=1`，`left=1`）。

## 2. 补全的流程能力（源码）

原有产品已具备校尺、排期、印片核销、领取/返还与轮用规则，但校尺只比较平方间距（镜像结果完全相同），且领取入口不核对纸面朝向、不识别同范围矛盾复测。本次新增：

| 文件 | 内容 |
|---|---|
| `src/shadowfolio/exposure/orientation.py`（新） | 原始标记三角形有向手性（`direct` cross<0→front；`mirrored` cross>0→rear，沿用 `gauge.ruler.specimen` 夹具约定）；`build_review` 按精确 scope + `through` 过滤，只让 active、三标记齐全、尺检 `clear` 的几何读数和 active 签注表决；输出 `consistent/contradiction/insufficient`、`supported_face`、`recommended_direction`、两方支持分组、排除记录、受影响图像/签注与课程；`conflict_scan` 跨范围追查矛盾；`conflict_message` 生成可追溯拒绝信息 |
| `src/shadowfolio/exposure/archive.py` | 新增动作方法 `orientation_review(scope, through)`、`conflicts(through, lesson, cabinet)` |
| `src/shadowfolio/artwork/plot.py` | 新增 `edge_set/reflected_path/stroke_mirror_invariant` 与 `DrawingDesk.sheet_orientation_proof`：解析与领取流同一摘要的真实 CSV，逐笔证明镜像是否改变笔边 |
| `src/shadowfolio/handoff/counter.py` | `claim` 在灯箱/窗口校验后、写凭据前，以领取时刻 `at` 为截止做朝向核对；`contradiction` 时抛 `evidence-conflict`（CLI 退出 2，HTTP 409），不写 claims、不扣片；成功响应增加 `orientation` 核对摘要 |
| `src/shadowfolio/workbench.py` | 注册入口动作 `orientation-review`、`evidence-conflicts`、`sheet-orientation`（CLI session 与 HTTP `/api/...` 均可用） |
| `src/shadowfolio/httpdesk.py` | `evidence-conflict` 映射 HTTP 409 |
| `tests/test_double_sided.py`（新，12 个用例） | 两库同尺异向、旧 take 不干扰、同范围矛盾可追查、截止/active/缺点过滤、领取保护、重启幂等、真实绘图镜像证明、HTTP 之外的全链路 |
| `docs/SPEC.md`、`docs/DESIGN.md` | 记录新契约、证据规则与双面课设计 |

既有 55 个测试 + 新增 12 个 = **67 个全部通过**（`python3 -m unittest discover -s tests`）。

## 3. 规定动作的执行结果（产物在 `run/out/`，库在 `run/db/`）

复现：`bash run/run_all.sh`（从干净的 `run/db`、`run/out` 重建全部库与转录，末尾跑全套测试）。跨进程复查：`python3 run/recheck.py`（结果写 `run/out/restart-recheck.json`）。

### 3.1 普通课 demo

`python3 -m shadowfolio demo` 退出 0（`run/out/demo.json`；库 `var/shadowfolio.db`，可重复运行）。

- 校尺 `intro-ruler`：`clear`，`peak_error=0`，三对平方距 16/9/25。
- 领取 `take-930d118b494c7d62e583a01cb5c6ab`（东箱 22 分），绘制流含灯笼 2 笔；28 分归还，回执 digest `6a9adb55…4665ee`。
- 料簿：2 张入、`intro-ticket` 耗用 1、`left=1`。普通校尺—印片—领取—返还用法保持不变。

### 3.2 两个新库比较西箱（从 CLI 入口读出）

分别用新库导入 `fixtures/lesson.json`（`run/db/lesson.db`）与 `fixtures/lesson-control.json`（`run/db/lesson-control.db`），再跑 `run/sessions/compare-reads.json`（`run/out/lesson-compare.json`、`run/out/control-compare.json`）。

| 西箱 w-two（through=18） | `lesson.json`（本次真班） | `lesson-control.json`（对照） |
|---|---|---|
| `survey-result west-gauge` | `clear`，`peak_error=0`，平方距 `hinge-pin=16 / hinge-notch=9 / pin-notch=25` | **完全相同**的读数与误差 |
| 报告 exposure_digest | `e260f0c3faf4…` | `d21aded6fc1e…`（原始标记坐标不同） |
| 原始几何手性 | `mirrored`，有向叉积 **+12**（notch 在 hinge 的 −X 侧 `[86,-24]`） | `direct`，叉积 **−12**（notch 在 +X 侧 `[92,-24]`） |
| 有效签注 `west-note` | observer `mei`，**face=rear**（13 分） | **face=front**（13 分） |
| `orientation-review` 裁决 | `consistent`，**supported_face=rear → recommended_direction=reverse** | `consistent`，**supported_face=front → recommended_direction=paper** |
| 西箱登记 `cabinet.face` | `rear`，`cabinet_agrees=true` | `rear`，`cabinet_agrees=false`（证据支持的观察面与登记面相反，仅作提示） |
| 东箱 e-two（两库相同） | direct + `east-note front` + 东箱登记 front → `front/paper`，一致 | 同左 |

结论：**两次校尺报告表面一模一样且零误差，但它们支持的西箱纸面朝向相反**；只有把原始校样的手性与实际曝光的观察员签注对账才能读出差异。旧 take `w-one`（上次换面试拍：lesson 中为 direct+front，control 中为 mirrored+rear）是独立 scope，时间线 `timeline lesson west` 显示 `w-one`(6–7) 与 `w-two`(12–13) 分开，不参与本次 w-two 裁决。

### 3.3 双箱课实际发片（东 30–40 / 西 40–50）

库 `run/db/main.db`：导入 `lesson.json` → `run/sessions/dual-print.json`（rotate 排期 + 挂载 `dual-layout/common-lantern` + 授权 `dual-ticket`，issued=29）→ `run/sessions/main-claims.json`。

印片票（`run/out/main-print.json`）：`mode=rotate`，`sheet_count=1`；东 `east-class`(30–40) 与西 `west-class`(40–50) 都指派同一片 `common-lantern`；`docket` 投放目的地 `['east','west']`；`coverage = {lantern: ['east','west']}`。

实际领取与回执（`run/out/main-claims.json`）：

| 时段 | 领取（at） | claim id | 入口朝向核对 | 归还（at） | 回执 |
|---|---|---|---|---|---|
| 东箱 `east-class` | 33 | `take-6f2bc505633c9a65dbf07b075e0355` | consistent / front / paper，与东箱 face=front 一致 | 40（窗口结束分钟，允许） | `receipt` at=40，sheet `common-lantern`，digest `0b23bdfa…665ee` |
| 西箱 `west-class` | 43 | `take-807f1007450b1f48b60fef78e4015c` | consistent / **rear** / reverse，与西箱 face=rear 一致 | 47 | `receipt` at=47，同片同 digest `0b23bdfa…665ee` |

- 老师领到的绘制流就是 `claim.drawing` 的 CSV（`run/out/main-claims.json` 中 `east-pick.drawing`），共 2 笔 `move…lift`：`lantern:rim`（8 顶点闭合 trace）与 `lantern:wick`（2 点 guide）；东、西两次返回的 CSV **逐字节相同（370 字符）**，且与回执/票上 digest 一致——不是目录宣称而无笔画。
- 归还后 `register dual-ticket` 有 2 条 claim + 2 张回执；`receipt` 按 claim id 可回读。
- 料簿（SQLite `sheet_usage` 直查）：`class-stock` 2 张，`dual-ticket amount=1`，**剩余空白片 1**；领取/返还不产生扣片。
- 此时 `evidence-conflicts through=47` 为空（尚未追加复测）。

### 3.4 从“已签印、未领取”的同作业快照重放

`run/db/base.db` 为导入 + 排期 + 授权后、零 claim 的同一作业（料簿已记 1 张耗用）；文件复制为 `replay-other.db` 与 `replay-current.db` 两份同快照。

**A. 先单独追加 `fixtures/recheck-other.json`（磁盘实际内容：`offtake-camera`/`offtake-note`，scope 是旧 take `w-one`，23/24 分，手性 direct、签注 front，与原 w-one 的 `west-old-a`/`west-old-note` 同向一致）。**

- 导入退出 0；随后 `replay-other-claim.json` 中西箱 43 分领取**成功**（`run/out/replay-other-claim.json`）：
  - claim id 仍为 `take-807f1007450b1f48b60fef78e4015c`（票+时段的确定性标识），`orientation=consistent/rear`；
  - 领到的绘图流与主课西箱原流**逐字节相同**（仅灯笼 2 笔，无 sleeve）；
  - 47 分归还，回执 digest `0b23bdfa…`；`register` 1 条 claim+receipt；库存 `left=1, usage=[{dual-ticket,1}]`；
  - w-two 裁决不受影响（consistent rear）；w-one 变成两组互证的 front 读数；`evidence-conflicts` 为空。
- 换进程运行 `run/recheck.py` 重复同一领取请求：返回同一 claim id、同一绘图流；复查前后库存完全不变，`debited_twice=false`；回执仍可读（at=47）。

**B. 用另一份同快照追加 `fixtures/recheck-current.json`（磁盘实际内容：`onscope-camera`/`onscope-note`，scope 正是当前 `w-two`，23/24 分；几何为 direct/cross−12、签注 face=front）。**

它与 w-two 原有有效证据（`west-a` mirrored/rear @12、`west-note` rear @13）构成**同范围、均有效、朝向互斥**的复测：

- CLI 领取 `run/sessions/replay-current-claim.json` 被入口保护拒绝，**进程退出码 2**，stderr（`run/out/replay-current-claim.stderr`）：
  - `{"error":"evidence-conflict", ...}`，消息列明：front 组 `onscope-camera`+`onscope-note` 与 rear 组 `west-a`+`west-note`，受影响 `images=onscope-camera,west-a witnesses=onscope-note,west-note`，并指引 `orientation-review/evidence-conflicts`、`surveys-compare` 核查后再领。
  - HTTP 入口同样返回 **409** `evidence-conflict`（`run/http_check.py` 起真实 HTTP 工作台校验，结果 `run/out/http-check.json`）；`/api/routes` 含三个新动作，拦截后库存仍为 `left=1`。
- 追加后的只读核查（`run/out/replay-current-verify.json`）：`orientation-review` = `contradiction`；`evidence-conflicts` 在 3 个范围中仅报 `lesson/west/wood-jig/w-two` 一处，含全部受影响曝光与课程 `lesson`；截止 18 的复查仍只看到原始 rear 证据（证明未发生/截止外读数不补齐）。
- 拒绝后 `register dual-ticket = []`（**没有写入 claim**），`board` 中西箱为 `awaiting-pickup`（49 分未到结束），库存仍 `left=1`、usage 仅授权时的 1 张。
- 换进程 `run/recheck.py` 再次尝试同一领取：仍抛 `evidence-conflict`；`register` 仍为空；库存前后不变。HTTP 侧由 `run/http_check.py` 统一复验：`replay-current` 领取返回 409、`replay-other` 幂等重复领取返回 200 同一凭据 `take-807f…`（均在 `run/out/http-check.json`）。

### 3.5 轮用片“无受矛盾影响动作”的实际绘图证明

`run/sessions/proof.json`（结果 `run/out/proof.json`）调用 `sheet-orientation`，解析的正是领取流所使用的已存页面 CSV（digest 与回执一致 `0b23bdfa…`）：

- 选用的轮用片 `dual-layout/common-lantern`：`lantern:rim`、`lantern:wick` 均 `mirror_invariant=true`，**`all_mirror_invariant=true, affected_actions=[]`**——同范围朝向矛盾改变不了其中任何一笔动作。
- 对照专片 `sleeve-layout/east-plate`（灯笼+袖口 paper）与 `west-plate`（灯笼+袖口 reverse）：灯笼两笔仍不变，而 `sleeve:cuff(trace)`、`sleeve:elbow(guide)` 均 `mirror_invariant=false`，被列为 `affected_actions`。这正是领取保护要拦截的“未经支持的旧描线内容”：一旦矛盾涉及含袖口的片，入口在证据矛盾消解前不予发放（单元测试 `test_current_contradiction_blocks_the_claim_and_keeps_books_clean` 等锁定该行为）。

## 4. 换进程复查与重复领取

`run/recheck.py` 是独立进程，重新打开三个持久库并输出 `run/out/restart-recheck.json`：

- `main.db`：2 条 claim、2 张回执（40/47），digest 全部与凭据匹配；库存 1。
- `replay-other.db`：新进程重复领取得到同一 `take-807f…`，回执可用，库存复查前后均为 `left=1 / amount=1`，**重复领取未重复扣张**（扣张只发生在授权事务，且同票重放授权本身幂等）。
- `replay-current.db`：新进程重复领取仍被 `evidence-conflict` 拦截，无 claim/回执，库存不变；矛盾与受影响曝光可再次读出。

SQLite 直查汇总：

| 库 | 票 | claims/receipts | `sheet_usage` | 剩余空白 |
|---|---|---|---|---|
| `run/db/lesson.db` | — | 0/0 | 无 | 2 |
| `run/db/lesson-control.db` | — | 0/0 | 无 | 2 |
| `run/db/main.db` | `dual-ticket`(rotate,1片) | 2/2 | class-stock→dual-ticket ×1 | 1 |
| `run/db/base.db` | `dual-ticket` | 0/0 | ×1 | 1 |
| `run/db/replay-other.db` | `dual-ticket` | 1/1 | ×1 | 1 |
| `run/db/replay-current.db` | `dual-ticket` | 0/0 | ×1 | 1 |
| `var/shadowfolio.db`（demo） | `intro-ticket` | 1/1 | ×1 | 1 |

（各 replay 库是 base 快照的文件副本，各自带同一授权扣片行；课堂实物交付以 `main.db` 为准：**本轮实际保留灯笼练习、实际耗片 1 张**。）

## 5. 测试与复现

```bash
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests        # 67 tests OK（原 55 + 新增 12）
bash run/run_all.sh                          # 一键重建上述全部库/转录并跑测试与 HTTP 核查
python3 run/recheck.py                       # 换进程复查，写 run/out/restart-recheck.json
python3 run/http_check.py                    # HTTP 入口 409/200 核查，写 run/out/http-check.json
python3 -m shadowfolio demo                  # 普通课验证
```

主要转录：`run/out/{demo,lesson-compare,control-compare,main-print,main-claims,proof,replay-other-claim,replay-current-claim.stderr,replay-current-verify,restart-recheck,http-check}.json`；编排脚本 `run/run_all.sh`、`run/recheck.py`、`run/http_check.py`，会话文档在 `run/sessions/`。

## 6. 结论

- 普通课 demo 与既有校尺/印片/领取/返还用法保持可用，67 个测试全绿。
- 两个新库的西箱校尺数值完全相同（零误差、平方距一致），但原始标记手性与观察员签注支持相反朝向：lesson 真班西箱为 rear→`reverse`（与西箱登记面一致），control 为 front→`paper`。
- 双箱课按东 30–40、西 40–50 完成真实发片：选择固定卡槽下不翻装的 rotate 轮用片，只保留两面适用的对称灯笼，**耗片 1 张**；两箱领取的实际绘图流逐字节相同且有真实笔画，归还回执与 digest 可查，库内仅扣 1 张。
- 追加旧 take 的 `recheck-other` 不影响当前课，西箱仍领取原内容并归还；追加同范围矛盾的 `recheck-current` 后，领取入口以 `evidence-conflict` 保护该范围，拒绝发放、不留 claim、不扣片，并能查到受影响曝光（`west-a/west-note` 与 `onscope-camera/onscope-note`）和课程 `lesson/west/w-two`；换进程复查结论不变，重复领取幂等且不重复扣张。
- 实际绘图证明选用轮用片不含任何受朝向矛盾影响的动作；含袖口的专片则被证明朝向敏感，正是闸门保护对象。
