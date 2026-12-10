# 影偶描线片工作台

## 本机运行

在本目录使用 Python 3.11。入门示例登记灯笼描线素材，校尺，领片并返还。`demo` 可重复运行并读回原回执。

```bash
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
python -m unittest discover -s tests -v
python -m shadowfolio demo
python -m shadowfolio bench --rounds 80
python -m shadowfolio fault-replay
```

`bench` 对每张 47 帧的标记表运行校尺，输出帧吞吐、单次校尺 p95 和 Python 分配峰值。`fault-replay` 重放缺点和三点塌缩，显示拒绝情况。

## 整理一堂课

`session 文件` 接受有序 `operations` 数组，每项含 `as`、`op`、`args`。可通过 `{"from":["前一步标签","字段",0]}` 引用前序结果。启用 `--db 路径` 可隔离不同课堂。`fixtures/intro.json` 列出从建档到签回执的完整操作。`fixtures/lesson.json` 和 `fixtures/lesson-control.json` 可各自在新库导入后查看东西箱的校尺结果与曝光明细。两份重测表分别用于追加旧曝光和当前曝光的读数。

工作台把素材、灯箱、料簿、曝光、校尺、排期、领片都存入一个 SQLite 库。指令流每个笔画由 `move` 开始，若干 `draw` 跟随，最终以 `lift` 收笔。课后归还后才允许下一堂课领取同一张轮用片。

### 双面课的朝向核对与领取保护

平方校尺只核对标记对间距，镜像摆放会得到完全相同的报告；`orientation-review scope through` 进一步用原始三标记三角形的有向手性（`direct→front`、`mirrored→rear`）与有效观察员 `face` 签注对账，只接受同一 scope、截止前、active、三标记齐全且尺检 clear 的读数。`evidence-conflicts` 扫描所有范围，列出有效复测互相矛盾时受影响的曝光记录和课程。`claim` 以领取时刻为截止执行该核对，同范围矛盾时返回 `evidence-conflict`（CLI 退出 2、HTTP 409）且不写领取、不扣片；`sheet-orientation layout sheet` 解析领取流同一摘要的 CSV，逐笔证明镜像是否改变笔边（对称灯笼为 `all_mirror_invariant=true`，袖口则列为受影响动作）。

`run/run_all.sh` 用 `fixtures/lesson.json` 与 `fixtures/lesson-control.json` 建两个对照库，完成东箱 30–40、西箱 40–50 的 rotate 灯笼轮用发片（耗 1 张），再分别追加 `fixtures/recheck-other.json`（旧 take，领取正常）与 `fixtures/recheck-current.json`（同范围矛盾，领取被保护），最后由 `run/recheck.py` 换进程复查回执、库存与幂等重复领取；完整证据见 `run/REPORT.md`。

## HTTP 工作台

```bash
python -m shadowfolio --db var/shadowfolio.db serve
curl -fsS http://127.0.0.1:18960/healthz
curl -fsS http://127.0.0.1:18960/routes
curl -fsS http://127.0.0.1:18960/api/stock -H 'Content-Type: application/json' -d '["class-stock"]'
```

先将该库用 `demo` 或 `session` 建档。业务路由采用 POST，JSON 请求体为操作参数数组，响应与 `session` 中对应操作相同。详情见 [操作契约](docs/SPEC.md) 和 [工作台设计](docs/DESIGN.md)。

## Compose 本地部署

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:18960/healthz
docker compose exec app python -m shadowfolio --db /data/shadowfolio.db demo
docker compose down
```
