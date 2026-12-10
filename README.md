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
