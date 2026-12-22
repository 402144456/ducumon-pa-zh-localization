# 《Ducumon PA Normal》GB 汉化总结（宝可梦红改版）

《Ducumon PA Normal v1d0d2》（Game Boy / Game Boy Color 宝可梦红系改版）的简体中文汉化记录：
文本提取、翻译、回填，自建中文文本渲染引擎，字体/菜单/名称表适配，以及 PyBoy 回归验证。

| 项目 | 内容 |
|---|---|
| 源 ROM | `Ducumon PA Normal v1d0d2.gbc`（本地副本 `source.gbc`，1,048,576 字节） |
| 源 ROM SHA-256 | `658060A75DA3C62DAB223920F926265BB1BA54783FDBA9FF68F63874876ADFC0` |
| 最终 ROM | `Ducumon PA Normal v1d0d2_CHS.gbc`（1,048,576 字节） |
| 最终 ROM SHA-256 | `7969CAF9DE12BDAA0CADD7ED46818912A0276ED3407CE204DA4A09E6F7F5508B` |
| 平台 / 模式 | Game Boy Color（CGB 特性）；GB/GBC |
| 验证 | PyBoy（GBC 模式）回归；未连接实体掌机 |
| 兼容性提示 | ROM 启动警告：原版 VBA 会白屏；电脑请用 Gambatte、BGB 或 VBA-M，手机正常 |

> 本仓库**不含游戏本体、ROM 和完整翻译文本**，只记录方法、工具脚本、验证结果，以及一份基于原存档生成的全物种存档。
> 游戏及相关素材版权归各自权利人所有。

> **本轮更新摘要**
> - 新增全 208 种宝可梦的 4 级闪光存档（PC 盒 1-11，原队伍保留，图鉴全见/全有）：`saves/Ducumon_PA_Normal_v1d0d2_CHS_AllShiny_Lv4.sav`。
> - 修复图鉴 Info 在“仅见过、未捕获”条目不显示身高体重与描述的问题；208 种图鉴 Info 现在都显示立绘、文字和描述。
> - 修复重复打开图鉴 Info 时顶部物种名/分类/身高体重标签丢失（字形缓存失效钩子）。
> - 修复 Start → 宝可梦 → 换取/状态 状态页的立绘、文字和技能页首个 PP 标签缺失；208 种逐只验证通过。
> - 修复图鉴 Info 面板的精灵、标签和身高体重显示损坏。
> - 修复战斗开场「出发小火龙!」的名字重复和 HUD 名字被覆盖，能力变化文本改为中文并去掉英文前缀。
> - 补全/纠正招式名与 208 个物种名，重排图鉴「信息/叫声/分布/退出」标签。
> - 复测 Start 菜单主角名字 → 训练家卡：PyBoy 下短暂白屏后正常进入。

## 1. 汉化范围

| 数据类别 | 数量 | 用途 |
|---|---:|---|
| `nondex` | 328 | 剧情、系统提示、菜单说明等非主线文本块 |
| `blocks2` | 1,761 | 主流程文本块 Part 2 |
| `blocks3` | 766 | 主流程文本块 Part 3 |
| `blocks4` | 24 | 主流程文本块 Part 4 |
| `dex` | 209 | 图鉴描述文本记录 |
| `ui` | 81 | 菜单/选项等固定 UI 字符串 |
| 图鉴分类 | 151 条（96 个唯一分类） | 所有图鉴条目的分类文字 |
| 名称表 | 677 项 | 道具 93、宝可梦 208、招式 253、属性 20、训练家职业 49、地图 54 |

运行时字库与构建规模（最终构建）：

- 正常 16×16 字库：1,920 字；紧凑 8×8 字库：767 字
- 文本/数据 payload：4,014 段
- 字形容量：2,822；最大字形 ID：2,815
- 正常字库、紧凑字库、payload 全部无溢出；无 UI 编码失败

## 2. 技术路线

### 2.1 文本提取、翻译与回填

- 按原 ROM 的字符串/文本块切分文本，保留 `<NEXT>`、`<LINE>`、`<PARA>`、`<CONT>`、`<PLAYER>`、`<NICKNAME>` 等控制码和占位符。
- 使用 JSON 按块保存译文（`nondex`、`blocks*`、`dex`、`ui` 等），翻译时只改文字，不移动控制码后的参数字节。
- 固定长度的 UI 字符串用 `encode_compact_ui` 保持原有“每行槽位长度”；菜单仍按原偏移索引。
- 名称表按原始变长记录回填，空格填充、`@`/`0x50` 终止处理，并兼容动态片段（`text_ram` 等），避免出现幽灵条目或索引错位。
- 紧凑字形 ID 的低字节避开 `$50`：若下一个 ID 的低字节为 `$50`，`GlyphStore` 会自动插入零字形占位，避免名称/能力表按 `@` 扫描时被误当作终止符。
- 中文文本按 16×16 双字节字形重新排版；页面切换优先使用整页重排（`<PARA>`/`<CNPAGE>`），避免原版 8px 滚动撕裂汉字。

### 2.2 中文文本引擎

- 自建引擎位于 bank `0x3D`；在 ROM0 用跳板挂接原版文本打印路径（`PlaceNextChar`、默认字符写入、滚动/换页等）。
- 两套字形：
  - 正常文本：16×16、2bpp，运行时动态生成/缓存到 VRAM；
  - 紧凑 UI：8×8，用于菜单、名称、图鉴分类等固定宽度槽位。
- 动态字形使用 CGB VRAM bank 1 的属性/字符块；文本引擎维护字形标记（glyph markers），用于滚动时同步窗口属性。
- 缓存重置分层：`CN_DONE`/`CN_PROMPT` 仅设置 `CACHE_STALE` 与 `BOX_CLEAR_FLAG`，等下一个文本框清除时再重置；`CN_CACHE_RESET_KEEP_TOP`（bank `0x3D:$4B00`）扫描顶部 12 行 marker 与 tilemap，保留仍在屏幕上的字形缓存条目，并把分配游标推到占用瓦片之外，防止战斗 HUD 名字、图鉴标签等被新文本覆盖。
- 图鉴面板修复：`ShowPokedexDataInternal` 的描述调用改为 ROM0 `$00A6` 跳板；跳板在 `$1A69` 打印描述前切到 bank `0x3D` 执行 `CN_FIX_DEX_ATTRS`，恢复 `rSVBK` 后再切回 bank `0x10` 调用 `$1A69`；`CN_DEXEND` 仍调用一次兜底。
- 图鉴 Info 缓存失效：`ShowPokedexDataInternal` 的首个 tilemap 填充调用（bank `0x10:$431A`）改为 ROM0 `$002F` 跳板；跳板将 `CACHE_FLAG` 置 0 后跳回 `$447E`，避免第二次打开时复用已被覆盖的顶部标签字形瓦片。
- 宝可梦状态页：`StatusScreen` 入口的 `CALL $22AE` 改为 bank `0x04` 缓存失效桥；`StatusScreen2` 结束等待前运行 PP 标签属性修复（清除 row 10/12/14/16、col 11-12 四组 PP 标签的 VRAM bank bit3）。
- 关键控制码处理：
  - `CN_NEXT` 按 `hUILayoutFlags` 的行距前进 20/40 字节；
  - `CN_PAGE` 等待按键、清除 4 行×18 列的文本框、重置字形缓存并对齐到第 13 行；
  - `CN_ROW_SHIFT` 处理文本块起始位置和 `<LINE>` 换行；
  - `<PARA>`/`<CNPAGE>` 整页重排，`no_scroll` 将可能造成滚动的 `<CONT>`/`<_CONT>`/`<SCROLL>` 替换为 `<PARA>`；
  - 滚动 hook 从 ROM0 `$0070` 跳到 bank `0x3D:$4A00`，同步移动字形标记；
  - `CN_FINISH_DEXEND` 位于 ROM0 `$0068`，保留 DE 后恢复原版 `<DEXEND>` 处理，用于 StarterDex 退出。

### 2.3 构建

```powershell
python -X utf8 scripts/build_full.py
```

构建流程：

1. 用 RGBDS 汇编 `cn_engine.asm`，取得符号与引擎二进制；
2. `zh_engine_lib.apply_engine` 写入 ROM0 跳板、bank 3D 引擎、标题/警告画面补丁；
3. 按数据表回填文本、名称表、图鉴分类、标题字形等 payload；
4. 将字库/属性表写入引擎预留的字库段和空闲区域；
5. 检查：payload 溢出、UI 行槽超长、字形容量、实际内容范围重叠。

最终构建输出：

```text
prompt-block overflows 0
blocks4 overflows 0
normal glyph chars 1920 compact chars 767 payloads 4014
new-block payload overflows 0
glyph capacity 2822 max glyph id 2815
wrote ...\Ducumon PA Normal v1d0d2_CHS.gbc 1048576
```

### 2.4 全物种闪光存档

仓库提供 `saves/Ducumon_PA_Normal_v1d0d2_CHS_AllShiny_Lv4.sav`（32768 字节，SHA-256 `9FD4207F53D92487BD09E992ECD0951270E4A6A53B49D69AA112BDEE885E8D6D`）。该存档基于原存档生成：

- 208 种游戏内宝可梦全部放入 PC 盒 1-11（盒 1-10 各 20 只，盒 11 为 8 只），全部为 4 级；
- 每只按属性配置 2-3 个招式（含叫声），保证状态页技能页有内容；
- 图鉴 208 种全部设为“见过 / 拥有”；
- 闪光按 Gen2 的 DV 条件写入（攻击 15、防御 10、速度 10、特殊 10，HP DV 8）；Gen1 存档本身没有独立的闪光位，这是数据层的表示；
- 当前盒为 1 号盒；盒子初始化标志、盒区 bank 2/3 的整盒校验与各盒校验、主存档校验和均已更新；
- 原队伍 6 只保持不变。

使用：把该文件复制为与 ROM 同名、扩展名为 `.sav` 的文件（例如 `Ducumon PA Normal v1d0d2_CHS.sav`），放进所用模拟器的存档目录；或者用 VBA-M / Gambatte / BGB 的存档管理载入。

## 3. 关键问题与修复记录

1. **StarterDex 退出异常**
   - 现象：图鉴预览页退出时跳回错误位置。
   - 修复：在 ROM0 `$0068` 增加 `CN_FINISH_DEXEND`，保留 DE 与原始 bank 后跳回原版 `<DEXEND>` 处理入口。

2. **招式菜单卡死 / 文本定位错误**
   - 现象：选择招式后文本行位置异常或卡住。
   - 根因：中文 16px 字形每行占两行 tile，`CN_NEXT` 的行距必须跟随 `hUILayoutFlags`。
   - 修复：按 layout flag 使用 20/40 字节行距；保留 `text_ram`、数值等动态片段控制码。

3. **名称表幽灵条目 / 空格结束符**
   - 现象：道具/招式/宝可梦名称表出现错位、重复或空白条目。
   - 修复：变长名称表逐项补足空格并以 `@` 结束；UI 行槽用原长度填充；重新检查所有名称表的索引与边界。

4. **滚动换行撕裂汉字**
   - 现象：长文本滚动后 16px 汉字被截成两半。
   - 修复：翻译阶段把 `<CONT>`/`<_CONT>`/`<SCROLL>` 改为 `<PARA>` 整页重排；保留原版滚动 hook，同步移动 glyph markers 和 bank 1 属性。

5. **整页清屏残留旧字**
   - 现象：翻页后第二行末尾出现上一页的残字/乱码。
   - 根因：`CN_PAGE` 原先连续清 72 字节，没有按 20 字节的行宽对齐，漏掉第 4 行末尾。
   - 修复：改为 4 行 × 18 列、按行跨步清除，再清除对应窗口属性。

6. **图鉴身高/体重数字乱码**
   - 现象：图鉴页数字被中文动态字库覆盖。
   - 根因：CGB 窗口属性 bit3 在选择 VRAM bank 0/1；数字单元格与动态字形 bank 冲突。
   - 修复：`CN_FIX_DEX_ATTRS` 将数字单元格改为 bank 0、标签/单位单元格改为 bank 1；在 `ShowPokedexDataInternal` 描述打印前由 ROM0 `$00A6` 跳板调用，DEXEND 处再调用一次兜底。

7. **图鉴分类/单位**
   - 151 个条目共 96 个唯一英文分类全部译为中文，并在原槽位长度内编码（不移动后续身高/体重/描述指针）。
   - 原版 `HeightWeightText` 模板替换为紧凑中文模板：`身高`、`体重`，单位改为 `磅`。

8. **标题画面中文标语**
   - 标题标语不是普通文本，而是 bank `0x1A:$402F` 的 1bpp 8×8 字模（tile `$60–$69`）加 bank `0x1:$440D` 的 tile 序列。
   - 复用 5 个 8×8 字形槽写入 Fusion Pixel 中文点阵，重写 tile 序列并将起始列从第 7 列移到第 8 列，显示“一起来干吧”。

9. **保存 / 选项 / 新游戏回归**
   - 验证了特殊开场三屏、男女选择、Oak 讲话整页分页、名字提示/菜单、选项页和保存提示/保存消息。
   - 保存确认界面右侧残留的“选项”文字与原版英文 ROM 一致，是原版保存界面的行为，不是汉化回归。

10. **构建清理与完整性检查**
    - 移除临时调试环境变量和逐字输出；
    - 增加 payload 实际内容范围重叠检查；
    - 清理前后 ROM 的 SHA-256 一致，确认调试代码移除本身不改变产物。

11. **战斗指令菜单四个选项分列**
    - 现象：第一行“战斗精灵”连在一起，右列光标仍按原版 `col15` 放置，看起来不像四个独立选项。
    - 根因：中文用 8px 紧凑字形后，每个双字选项只占 2 个 tile 宽度，“战斗”和“精灵”之间没有留白；右列光标坐标仍是英文版的文字起始坐标。
    - 修复：
      - `CN_CGLYPH` 在 `wTextBoxID = $0B`（战斗菜单）且目标单元格为第 14 行第 12 列时，先调用 `CN_CLEAR_BOX_ATTRS` 清掉该格的 bank1 属性，再跳过一格，让第一行显示为 `战斗 精灵`；第二行本来就有空格，仍为 `背包 逃跑`。
      - 将战斗菜单右列光标的清除坐标从 `col15` 改为 `col12`（两处清除地址），并把设置右列光标的 X 坐标从 `0x0F` 改为 `0x0C`；框选右列时箭头正好落在列间空位。
    - 验证：初始战斗菜单和二次打开（包括带旧字形属性的状态）都显示四个独立选项；上下左右光标位置正确；`战斗`、`背包`、`精灵`、`逃跑` 四个命令可分别进入招式菜单、背包、宝可梦菜单和逃跑提示。

12. **图鉴 Info 精灵/标签/数值损坏**
    - 现象：完整图鉴 Info 的精灵图破碎，身高标签/数字出现错字或带错 VRAM bank1 属性。
    - 根因：上一屏的顶部 `GLYPH_MAP` marker 未清理，精灵和数字单元格被写入 bank1 属性；`CN_FIX_DEX_ATTRS` 曾在 `SVBK=2` 时用栈保存/恢复调用者的 WRAM bank，导致返回栈落到错误位置。
    - 修复：在描述打印前由 ROM0 `$00A6` 跳板调用修复；`CN_FIX_DEX_ATTRS` 增加顶部 stale marker 清理、数字区 marker 清除和数字/标签/单位 bank 属性修正，并用寄存器 `C` 暂存 `rSVBK`，避免跨 WRAM bank 的栈恢复；完整图鉴 Info 与 StarterDex 预览复测通过。

13. **战斗开场和能力变化文本中的名字/英文覆盖**
    - 现象：开场文字显示「Go! 小火龙!小火龙!」或 HUD 名字被后续字形覆盖；能力变化显示 `Attack`/`Enemy`/`倒了` 等英文或错字。
    - 根因：`CN_DONE`/`CN_PROMPT` 过早清缓存，战斗 HUD 名字与消息共用字形瓦片；Go 文本槽只有 5 字节，译文需要同时保留字符和 `@` 终止符；`StatModTextStrings` 仍为英文；缓存重置复用了仍显示在屏幕上的 HUD 字形瓦片。
    - 修复：`CACHE_STALE` 延迟重置；Go 槽改为「出发@」；能力表改为紧凑中文并逐项 `@`；清空内置 `EnemyText` 前缀；新增顶部字形保留缓存重置。复测：`出发小火龙!`、`杰尼龟的攻击降低!`、`小火龙的防御降低!`，HUD 名字不再被覆盖。

14. **招式/物种名称表与图鉴标签**
    - 现象：部分招式名重复或错译；Charmander 第三个技能读到错误名称；蛇纹熊等新物种未汉化；图鉴侧菜单仍是英文。
    - 根因：紧凑字形低字节 `$50` 被名称表扫描当成终止符，GetName 索引错位；物种表只到 170 项；图鉴标签指针/槽位未更新。
    - 修复：`GlyphStore` 在低字节为 `$50` 时插入占位；修正重复招式译名；物种名扩到 208 项；重排图鉴「见/有/战斗图鉴/信息/叫声/分布/退出」并更新三处指针。名称表逐项 `@` 终止与 GetName 全表扫描通过。

15. **剧情文本校正**
    - Oak 实验室 block 938 中的「关都的库尔特」按原文改为「城都的库尔特」。

16. **图鉴 Info“仅见过”条目不显示身高体重与描述**
    - 现象：存档中只见过、尚未捕获的杰尼龟等条目，图鉴 Info 的精灵破碎，蓝色描述框空白。
    - 根因：`ShowPokedexDataInternal` 在 bank `0x10:$43C7` 保留原版 `LD A,C; AND A; JP Z,$442D` 所有权分支；C=0 时直接跳到等待按键，跳过身高体重、描述和描述前的 `CN_FIX_DEX_ATTRS` 修复。
    - 修复：将 `$43C9` 的三字节 `JP Z` 改为 `00 00 00`；所有“见过”的条目都会走完整面板与描述钩子。208 种图鉴 Info 的立绘/文字检查通过（见 §4）。

17. **重复打开图鉴 Info 后顶部名称/标签丢失**
    - 现象：第一次打开完整，退出后再次打开同一图鉴 Info，物种名、分类、身高/体重标签消失，描述和精灵仍在。
    - 根因：图鉴 Info 每次进入都会重载字体/精灵数据；中文引擎在上一次屏幕留下的 `CACHE_FLAG` 仍为有效状态，绘制顶部标签时复用了已经被覆盖的字形瓦片。
    - 修复：在 bank `0x10:$431A` 的首个 tilemap 填充调用处改走 ROM0 `$002F` 跳板；跳板置 `CACHE_FLAG=0` 后跳回 `$447E`，下一次字形绘制会重新初始化缓存与顶部 marker。连续第二、第三次打开已复测正常。

18. **宝可梦状态页立绘、文字与第一个 PP 标签缺失**
    - 现象：从 Start → 宝可梦选择精灵进入状态页后，第一页精灵出现白块，攻击/防御/速度/特攻等标签缺字，ID/训练家数字乱码；第二页招式页第一个 `PP` 标签不显示。
    - 根因：上一屏遗留的顶部 glyph marker 给状态页精灵/文字单元写入 VRAM bank1 属性；第二页的 PP 标签使用 tile `$72`，第一组 PP 单元保留了上一页的 bank1 位。
    - 修复：StatusScreen 入口的 `CALL $22AE` 改走 bank `0x04` 缓存失效桥（先清缓存、再跳回 `$22AE`）；StatusScreen2 的结束等待调用改走 PP 标签属性修复例程，在 VBlank 清除 row 10/12/14/16、col 11-12 的 bank1 位。208 种状态页第一页/技能页均已遍历验证。

## 4. 验证

验证环境：PyBoy（GBC 模式，`window='null'`、`sound_emulated=False`、`sgb_border=False`）。

已回归的流程：

- 标题、主菜单、继续游戏；
- 新游戏特殊开场三屏、男女选择、Oak 讲话多页分页、名字提示与姓名菜单；
- 开始菜单、队伍菜单、选项页；
- 战斗菜单（四个选项分列、四方向光标，以及战斗/背包/精灵/逃跑选择）；
- 战斗开场和 Growl/Tail Whip 能力变化文本（双方 HUD 名字、Go 文本、攻击/防御/降低）；
- 完整图鉴与 StarterDex 预览（数值、分类、身高/体重、两页切换与退出、Info 面板精灵与描述）；
- 开始菜单选择主角名字进入训练家卡（PyBoy 下短暂白屏过渡后正常显示）；
- 背包（道具名、数量、查看说明）；
- 状态页；
- 保存提示、保存消息与保存后回到地图。

验证结果：

- 无 UI ENCODE FAIL、无 STILL OVER、无实际 payload 重叠、无溢出；
- 标题/图鉴/背包/状态/对话页面均能显示中文，未观察到卡死或字形撕裂。
- 图鉴 Info 的数字/标签属性检查通过（数字走 bank0，标签与单位走 bank1，数字区 marker 清零）；
- 名称表逐项 `@` 终止、GetName 扫描与终结点索引一致。
- 全 208 种图鉴 Info 自动遍历：208/208 打开成功，立绘非空、顶部文字存在，208/208 的精灵单元格没有 VRAM bank1 属性污染；部分长描述会自然分页到第二/第三页。
- 全 208 种宝可梦状态页自动遍历：通过 Start → 宝可梦逐个进入状态页第一页和第二页（技能页）；208/208 立绘、能力/ID/训练家文字、技能名和 PP 标签均完整；有野外技能（如挖洞）的物种会先经过野外技能菜单，再选状态。
- 全物种存档在 PyBoy 中正常加载：继续游戏摘要显示图鉴 208，图鉴列表显示“见 208 / 有 208”，原队伍保留；盒区格式和 bank 2/3 校验和已由生成脚本自检。

截图：

![标题画面](docs/title.png)

![中文图鉴页](docs/dex_zh.png)

![背包查看说明](docs/bag_desc.png)

![Oak 讲话分页](docs/oak_speech.png)

![战斗菜单：四个选项（左列）](docs/battle_menu.png)

![战斗菜单：右列光标](docs/battle_menu_right.png)

![图鉴 Info 修复](docs/dex_info_fixed.png)

![图鉴 208（全物种存档）](docs/all_dex_208.png)

![图鉴 Info 再次打开：顶部文字正常](docs/dex_info_reopen_fixed.png)

![状态页立绘与文字修复](docs/summary_fixed.png)

![状态页技能页：PP 标签齐全](docs/summary_moves_fixed.png)

![战斗开场：出发小火龙](docs/battle_go.png)

![能力变化文本](docs/stat_message.png)

![能力变化文本：我方被降能力](docs/stat_message2.png)

## 5. 已知限制

- `No.`、`HP`、`Lv`、`ID`、`′/″` 等保留为通用符号/缩写；标题 Logo、版本号和 Game Boy 产品名为品牌原文。
- 验证使用 PyBoy 模拟器，未在实体掌机上验证；原版 VisualBoyAdvance（VBA）会白屏（ROM 启动警告建议电脑改用 Gambatte、BGB 或 VBA-M，手机正常）。
- 若沿用旧版本的即时存档或旧中文昵称，紧凑字形编号变化可能导致已保存昵称显示错字；建议新开档或重新起名。
- 正常 16×16 字库已达 1,920 字上限，紧凑 8×8 字库为 767（上限 768）；后续新增文字需先复用字符或清理字库。
- 仓库内脚本是方法参考版本；缺少源 ROM、完整翻译数据、字体和本地工具时不能直接重建最终 ROM。

## 6. 仓库内容

```text
README.md
attr_lut.bin                 引擎使用的属性地址查找表
scripts/
  cn_engine.asm              中文文本引擎（RGBDS 汇编）
  build_full.py              主构建/回填脚本
  zh_engine_lib.py           引擎应用、字形表与 ROM 补丁
  text_encode.py             文本 token 编码
  layout_text.py             中文行/页排版
  fusion8.py                 Fusion Pixel 8×8 字形提取
docs/
  title.png
  dex_zh.png
  bag_desc.png
  oak_speech.png
  battle_menu.png
  battle_menu_right.png
  dex_info_fixed.png
  all_dex_208.png
  dex_info_reopen_fixed.png
  summary_fixed.png
  summary_moves_fixed.png
  battle_go.png
  stat_message.png
  stat_message2.png
saves/
  Ducumon_PA_Normal_v1d0d2_CHS_AllShiny_Lv4.sav   208 种 4 级闪光存档（32768 字节）
```

## 7. 复现所需材料（未随仓库提供）

- `Ducumon PA Normal v1d0d2.gbc`（源 ROM）；
- 提取后的文本块和翻译数据：`nondex.json`、`blocks2_src.json`、`blocks3_src.json`、`blocks4_src.json`、`dex.json`、`ui_specs.json`、`name_tables.json`、`dex_categories_en.json` 以及对应的 `tr/*.json`；
- 标题 tile 快照 `source_title_tiles_A0_DF.bin`；
- RGBDS（`rgbasm.exe` / `rgblink.exe`）；
- GNU Unifont 字库 `unifont.hex`；
- `pokered` 的 `font.png`（用于原版 ASCII 字模）；
- Fusion Pixel 8px 字体 `fusion-pixel-8px-monospaced-zh_hans.otb`；
- Python 依赖：`Pillow`、`fonttools`；验证另需 PyBoy。

脚本中的路径已改为“脚本目录/仓库根目录”的相对布局；放置上述材料后按 `build_full.py` 的数据读取路径调整即可。

## 8. 工具与致谢

- 汇编/链接：RGBDS
- 运行验证：PyBoy
- 正常字形参考：GNU Unifont
- ASCII/原版字模参考：pret/pokered
- 紧凑 8×8 字形：Fusion Pixel 8px 字体

本仓库只包含汉化方法、引擎代码、脚本、少量验证截图和一份全物种存档；游戏 ROM 本身及完整翻译文本不在此发布。
