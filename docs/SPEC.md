# 影偶描线片工作台操作契约

本服务使用整数格坐标，原点在素材左上方。透明片的 `axis` 是纸面翻转轴。摄像标记的坐标可为负。课次分钟是教室排期时钟上的整数，领取窗口左闭右开，允许在结束分钟返还。所有记录键用小写英文字母开头，可含数字和短横线。对已经写入且内容不同的同一编号返回冲突。

## 记录和校尺

`exercise` 收 `id/title/sheet/strokes`。`sheet` 含 `width/height/axis`，`strokes` 项为 `id/tool/vertices`。`cabinet` 收 `id/label/bed/face`，其中 `face` 为 `front` 或 `rear`。`receive` 收 `id/kind/width/height/sheets`，`stock lot` 返回可用片和每张票的耗用。`find-stock` 按目标灯箱、可用尺寸和张数筛选可用透明片。

`capture` 接受 `images` 与 `witnesses` 两列记录。共用字段 `id/scope/at/active`，`scope` 由 `lesson/cabinet/rig/take` 组成。`images` 还保存 `reader` 和三枚校样标记，各含 `mark/point/valid`。`witnesses` 还保存 `face/observer`。`capture-evidence` 接收同一组 `scope` 和截止分钟，原样回读两列。`timeline lesson cabinet` 查看该箱曝光次序。取景终端可通过 `export-capture` 导出一行一条的 NDJSON，`transfer` 导入同格式原始记录。

`orientation-review` 收 `scope/through`，把原始标记三角形的手性（hinge→pin 与 hinge→notch 的有向叉积；`direct` 对应 `front`、镜像 `mirrored` 对应 `rear`，沿用 `gauge.ruler.specimen` 的夹具约定）与有效观察员签注的 `face` 相互核对。只统计同一 `scope`、`at<=through`、`active`、三标记齐全且尺检 `clear` 的几何读数和有效签注；旧 take、停用记录、缺点/共线/超差读数和截止后读数只列入 `excluded`，不参与表决。返回 `status`（`consistent/contradiction/insufficient`）、`supported_face`、`recommended_direction`（front→`paper`，rear→`reverse`）、两方支持分组、受影响记录与机柜 `face` 核对结果。`evidence-conflicts` 收可选 `through/lesson/cabinet`，扫描全部曝光范围，返回所有矛盾范围及其 `positions`、`affected_images/affected_witnesses`、课程与灯箱，供追查受影响曝光和课程。

`ruler` 接受 `id/rig/revision/squares/tolerance/minimum`。`survey` 收 `id/scope/through/ruler`，各标记对的平方间距逐项校核。有效点不足、读数弃置、标记共线或间距超限分别记录。`surveys-compare` 收前后报告编号，返回读数范围和增减记录。`survey-result id` 读回已存报告。平方间距与手性无关：镜像曝光的校尺报告可以与正向报告完全相同，必须结合 `orientation-review` 与签注才能确定纸面朝向。

## 印刷排期

`mount` 收 `id/title/sheets`，每张片含 `id/layers`，每层含 `exercise/direction`，方向为 `paper` 或 `reverse`。`preview layout sheet offset limit` 分页读绘图笔画，`tool-budget layout sheet` 读工具移动量。`sheet-orientation layout sheet` 解析该页与领取流同一摘要的实际 CSV，逐笔比较笔画边集关于纸面 `axis` 镜像前后是否一致，返回 `all_mirror_invariant` 与 `affected_actions`；对称灯笼不受朝向矛盾影响，不对称袖口会被列为受影响动作。

`schedule` 收 `id/mode/sittings`，每个时段指定 `id/scope/begin/end/survey`。`dedicated` 指定每个时段专片，`rotate` 让不相交时段使用同一张片。`authorize` 收 `id/lesson/layout/lot/operator/issued/assignments`，`assignments` 以时段编号为键。授权时核对排期、取景范围、校尺、绘图尺寸及实存空白片。`estimate` 预估耗材，`docket ticket` 给实际待印片和投放位置，`coverage ticket` 对照已印教学练习。

## 柜台交接

`claim` 收 `ticket/sitting/cabinet/staff/at`，成功返回凭据、绘制 CSV、练习目录和 `orientation` 朝向核对摘要。领取前以领取时刻 `at` 为截止对该时段 `scope` 做 `orientation-review`：若同一范围存在互相矛盾的有效复测（`status=contradiction`），入口以 `evidence-conflict` 拒绝发放（HTTP 409，CLI 退出 2），错误消息列出对立观察面、受影响图像与签注编号及课程/灯箱，且不写入 claims、不扣片；旧 take、停用/缺点/超差/未发生读数均不参与该判定。同一请求重复领取仍幂等返回原凭据，不重复扣张数。`reload claim cabinet at` 供仍在使用的灯箱重取指令。`return` 收 `claim/digest/at`，只有源票匹配才写入回执。`receipt` 按领取标识回读，`register` 按印片票核查交接，`board ticket at` 输出所在灯箱及状态。业务错误在 CLI 输出 JSON 并返回 2，HTTP 使用 404、409 或 422。
