# IMAX GT 放票监控（多影片可配置）

通过 GitHub Actions 每 5 分钟自动查询猫眼排片接口，监控 **万达影城（华南MALL-IMAXGT激光店）**（`cinemaId=1485`）多部影片的 **周末及法定节假日** IMAX GT 厅新放票，并通过 **Bark** 推送到手机（点击通知直达猫眼选座页）。

默认已配置监控：
- **《复仇者联盟5》**（`id: 1474442`）
- **《沙丘3》**（`id: 1503101`）

## 1. 配置 Bark 推送（必填）

1. 打开本仓库的 **Settings → Secrets and variables → Actions → New repository secret**
2. Name 填：`BARK_URL`
3. Secret 填你的 Bark 推送地址（如 `https://api.day.app/你的Key`，或直接填 `你的Key`）
4. 进入 **Actions → Monitor IMAX GT Tickets → Run workflow**，勾选 **发送一条测试 Bark 通知** 点运行，手机收到通知即配置成功。

## 2. 修改监控电影列表（二选一）

- **方式 A（推荐）**：直接编辑仓库根目录的 `config.json`，在 `movies` 数组里增删电影（`id` 可选，只填 `name` 关键词也能模糊匹配）：
  ```json
  {
    "name": "流浪地球3"
  }
  ```
- **方式 B**：在 **Settings → Secrets and variables → Actions → Variables** 新建变量 `MOVIE_NAMES`，填入逗号分隔的片名（例如 `复仇者联盟5,沙丘3,流浪地球3`），会优先覆盖 `config.json` 中的影片列表。

## 3. 规则说明

- **监控日期**：仅监控周六、周日及国务院 2027 年法定节假日（元旦、春节、清明等），自动跳过调休上班日。如想监控全部日期，将 `config.json` 中 `only_weekends_and_holidays` 改为 `false`。
- **去重机制**：已推送过的场次按「影片 ID → 日期 → 场次号」记录在 `state.json`，不会重复刷屏。
- **停止监控**：可在 **Actions → Monitor IMAX GT Tickets → 右上角 `...` → Disable workflow** 关闭定时任务。
