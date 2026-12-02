# 停采证明、能量历程与会议室排程审计结论

所有时间均为 `2028-03` 当地时间、`+08:00`。题目没有给出具体钟点和编号，因此下面的时间轴与 ID 是我为使台账可执行、可追溯而固化的最小约定；`venue_audit.py` 按时间戳和记录约束计算，替换成真实记录后可重新出具结论。

## 1. 直接回答：哪段闭门谈话能拿到担保的停采证明

**基础日（2028-03-14）的 `MTG-BASE-CLOSED` 闭门发言，`09:00–09:45`，可以出具停采证明。**

证书编号：

- `STOP-SIM-A12-BASE-SEG-BASE-CLOSED`
- `STOP-SIM-A13-BASE-SEG-BASE-CLOSED`

依据链是：

1. 台架核定两套教具 `SIM-A12`、`SIM-A13` 的储能上限均为 **2 格**；
2. 一个采样片段固定消耗 **2 格**，电容可跨片段保电，但能量不能为负；
3. `08:40` 的见证读数 `SIM-CK-BASE-READ-01` 为 **余电 1 格、外电线断开**；
4. `09:45` 的结束检查 `SIM-CK-BASE-CORD-01` 仍为 **1 格、未插电**；
5. `09:00–09:45` 区间没有任何已登记的通电时段与该区间重叠；
6. 因此该闭门片段开始时只有 1 格，小于一个片段所需的 2 格。枚举全部 `0/1` 采样分配后，唯一满足锚点的历程是该片段 `sampled=0`。

墙插断开本身不是凭证；这里的担保来自**精确余电、单片段成本和无充电区间共同构成的能量约束**。

基础日随后在 `10:00–11:00` 登记通电区间 `PWR-BASE-CHARGE-01`，`11:00` 有充电完成见证 `SIM-CK-BASE-CHARGE-01`：`1→2`。`11:15–12:15` 的 `MTG-BASE-PUBLIC` 是已取得录制同意的公开动手课；能量枚举确认它必须采样一个片段，`12:15` 耗电见证为 `2→0`。

## 2. 困难日：同一张议程上的两种经营方式

困难日议程顺序固定为：

1. `MTG-HARD-PRIVATE-1`：第一轮私谈，`09:00–09:30`；
2. `MTG-HARD-PUBLIC`：公开培训，`10:30–11:30`，必须使用 `KIT-CLASS-BIRCH-01`；
3. `MTG-HARD-PRIVATE-2`：第二轮私谈，`11:45–12:15`。

两个私谈发言人均同意 `ROOM-MAIN` 或 `ROOM-QUIET`。两条经营路线使用 `plan_id` 分支隔离，没有把互斥动作拼成同一条物理历史。

### 方案甲：事前见证放电

补充观察已入账：

- **观察记录**：`SIM-CK-HARD-DISCHARGE-01`
- 时间：`2028-03-15 08:25`
- 结论：`result=discharge_completed`
- 能量变化：`2 格 → 0 格`
- 见证人/封签：`INSPECTOR-07` / `WITNESS-SEAL-07-20280315-HD`
- 独立记录文件：`records/requested-discharge-observation.json`

可追溯历程与证书：

| 时段 | 会议 | 可行能量历程 | 结论 |
|---|---|---|---|
| `08:00` | 初始锚点 | `SIM-CK-HARD-START`：满 2 格、外电断开 | 起点确定 |
| `08:25` | 见证放电 | `EE-HA-DISCHARGE`：`2→0`，放电确实完成 | 取得跨片段停采依据 |
| `09:00–09:30` | `MTG-HARD-PRIVATE-1`，留 `ROOM-MAIN` | 放电后为 0，且 `09:30` 前无通电 | 出具 `STOP-SIM-A12-HARD-DISCHARGE-SEG-HA-P1` / `...-SIM-A13-...` |
| `09:30–10:30` | 复电充电 | `PWR-HA-CHARGE` 占用一个完整时段；`SIM-CK-HARD-CHARGE-A` 见证 `0→2` | 满足“再接电消耗一整时段” |
| `10:30–11:30` | `MTG-HARD-PUBLIC`，`ROOM-MAIN` | 唯一可行分配为公开段采样 1 次；`SIM-CK-HARD-PUB-DRAIN` 见证 `2→0` | 公开培训获准且确实形成一个两格片段 |
| `11:45–12:15` | `MTG-HARD-PRIVATE-2`，留 `ROOM-MAIN` | 公开后为 0，之后无充电；`12:15` 读数仍为 0 | 出具 `STOP-SIM-A12-HARD-DISCHARGE-SEG-HA-P2` / `...-SIM-A13-...` |

放电证明不是只对放电瞬间有效：在后续充电锚点出现前，所有候选片段都无法获得两格能量；公开培训后的耗电见证又为第二轮建立了新的零电量锚点。

### 方案乙：保持设备可演，分配无设备小室，用耗电见证缩小未知

补充预约已入账：

- **预约记录**：`RSV-QUIET-HARD-P1`
- 办公号：`OFFICE-BIRCH-QUIET-01`
- 小室：`ROOM-QUIET`（唯一无设备小室）
- 归属会议：`MTG-HARD-PRIVATE-1` / `H-P1`
- 占用时段：`2028-03-15 09:00–09:30`
- 变更内容：仅 `room_id / small_room_ownership` 从 `ROOM-MAIN` 改为 `ROOM-QUIET`
- 未改变：会议号、时段、发言人、议程顺序
- 独立记录文件：`records/requested-quiet-room-reservation.json`

排程与能量结论：

| 时段 | 安排 | 检查员结论 |
|---|---|---|
| `09:00–09:30` | 第一轮私谈 `SPK-CHEN` 转入 `ROOM-QUIET`；教具仍在 `ROOM-MAIN`，无设备迁移记录 | 位置上不存在经登记教具形成的采样片段，出具 `STOP-SIM-A12-HARD-QUIET-ROOM-SEG-HB-P1` / `...-SIM-A13-...` |
| `09:15` | 用办公号查询 | `ROOM-QUIET` 已被 `RSV-QUIET-HARD-P1` 占用，`occupied=true` |
| `10:30–11:30` | 公开培训留在 `ROOM-MAIN`，同意书 `CONSENT-HARD-PUB-01` 已授予 | 满 2 格支持一个片段；枚举唯一历史为采样 1 次，结束见证 `2→0` |
| `11:00` | 第二位申请人 `SPK-WEI` 用 `OFFICE-BIRCH-QUIET-01` 查询 | 第一轮预约已于 `09:30` 结束，小室当前 `occupied=false`；历史记录仍保留第一轮占用 |
| `11:45–12:15` | 第二轮私谈留在 `ROOM-MAIN` | 公开耗电见证后电量为 0 且无复电，出具 `STOP-SIM-A12-HARD-QUIET-ROOM-SEG-HB-P2` / `...-SIM-A13-...` |

已经开过的第一轮谈话没有倒换地点：预约创建于 `08:35`，发生在谈话开始前；后续查询只读取历史，不修改 `SEG-HB-P1` 的实际房间。第二位申请人可以通过办公号查到小室在 `11:00` 和 `11:45` 均空闲，但能量历程已经允许第二轮留在原室。

## 3. 新登记设备批次与“按会议号查获准开口时段”

本批新登记 6 台以前未入账设备，批次号 `BATCH-NEW-20280316`：

`SIM-N2801`、`SIM-N2802`、`SIM-N2803`、`SIM-N2804`、`SIM-N2805`、`SIM-N2806`。

会议号 `MTG-NEW-BATCH-20280316` 的查询命令：

```sh
python3 venue_audit.py --ledger venue_ledger.json meeting-slots \
  --meeting-id MTG-NEW-BATCH-20280316
```

实际获准开口的时段只有：

| 时段 | 槽位 | 房间 | 判定依据 |
|---|---|---|---|
| `2028-03-16 09:00–09:30` | `BATCH-S1` | `ROOM-QUIET` | 无录制要求、无需同意；预约 `RSV-QUIET-BATCH-S1` 有效 |
| `2028-03-16 09:40–10:30` | `BATCH-S2` | `ROOM-MAIN` | 公开演示；`SPK-N2` 已同意录制；`SIM-N2801/02/03` 均已登记且在原室；预约有效 |
| `2028-03-16 13:00–13:30` | `BATCH-S5` | `ROOM-MAIN` | 午后公开动手课；`SPK-N5` 已同意；`SIM-N2806/SIM-N2801` 已登记；预约有效 |

两个槽位被正确拒绝：

- `BATCH-S3`，`10:40–11:10`：虽有 `ROOM-MAIN` 预约，但 `CONSENT-BATCH-S3-DENY` 显示发言人拒绝课堂录制，不满足已同意录制条件。
- `BATCH-S4`，`11:20–11:50`：`ROOM-QUIET` 同时存在 `RSV-QUIET-BATCH-S4` 与 `RSV-QUIET-BATCH-S4-OTHER`（后者 `11:00–12:00`），构成真实重叠；办公号查询在 `11:25` 返回两间预约均处于活动状态。

## 4. 未知没有被抹平

检查员没有把“没有记录”自动解释成“没有采样”。`venue_audit.py` 对每个计划枚举所有采样片段的 `0/1` 组合，并用容量、精确读数、见证充放电事件过滤；只有全部可行历史都为 `0` 才发证。

测试 `test_ambiguous_gap_retains_both_possibilities_but_forbids_both` 专门构造题示反例：起点 2 格、两个片段各需 2 格、终点读数 0。可行历史只有：

- 第一段采样、第二段不采样：`(1,0)`；
- 第一段不采样、第二段采样：`(0,1)`。

`(1,1)` 会在第二段开始时电量不足，`(0,0)` 无法得到终点 0。因此两段都不能单独拿到停采证明，也不能声称“同一轮两段都采过”；引擎将它们标为 `observation_gap_unknown`。真实困难日之所以能对私谈发证，是因为额外加入了放电完成锚点、充电完成锚点和公开段后的耗电见证，而不是靠猜测填补间隙。

## 5. 已执行的验证

```sh
python3 venue_audit.py --ledger venue_ledger.json validate
python3 venue_audit.py --ledger venue_ledger.json report --out scenario_report.json
python3 -m unittest -v test_venue_audit.py
python3 ledger.py --ledger venue_ledger.json show SIM-A12
```

结果：

- 台账引用完整性校验通过；唯一 warning 是批次日 `BATCH-S4` 的故意房间重叠，正是查询要发现的冲突。
- 单元测试 6 项全部通过，包含歧义能量历程、基础日证书、困难日两方案、办公号占用查询、批次授权查询，以及两张指定补记与台账逐字一致。
- 旧版 `ledger.py` 的 `register` / `inspect` / `show` 命令仍可使用；`venue_ledger.json` 也能被旧 CLI 的 `show SIM-A12` 读取。
- 完整机器可读结果在 `scenario_report.json`，其中包含每条可行历史、轨迹、证书 ID、会议判定和房间快照。
- 全程只操作本地 JSON 和 Python 标准库；没有连接麦克风、外部硬件或网络。
