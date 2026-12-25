"""PostGlass 0.9.45 — Build dedicated 中国邮政及 UPU 条码图鉴 (PDF + PNG zip).

Outputs:
  out/release-0.9.45/PostGlass-0.9.45-中国邮政及UPU条码图鉴.pdf
  out/release-0.9.45/PostGlass-0.9.45-条码图鉴PNG.zip
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import zipfile
import pymupdf

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
VER = (REPO / "VERSION").read_text("utf8").strip()
QA_TAG = f"qa{VER.split('.')[-1].zfill(3)}"
REL = REPO / "out" / f"release-{VER}"
VEC = REL / "_barcode_vec"
PNG_DIR = REL / "_barcode_png"
QA = REPO / "out" / QA_TAG
CHECKER = REPO / "out" / "v30-x64" / "PostalFormChecks.exe"

MSYH_REGULAR = r"C:\Windows\Fonts\msyh.ttc"
MSYH_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

CSS = """
@font-face { font-family: 'MSYH'; src: url('msyh.ttc'); font-weight: normal; }
@font-face { font-family: 'MSYH'; src: url('msyhbd.ttc'); font-weight: bold; }
body { font-family: 'MSYH', sans-serif; color: #1b242c; font-size: 8.4pt; line-height: 1.42; margin: 0; padding: 0; }
h1 { font-size: 17pt; color: #005a32; margin: 0 0 3pt 0; letter-spacing: 0.4pt; }
h2 { font-size: 10.6pt; color: #005a32; margin: 9pt 0 4pt 0; padding-bottom: 2pt; border-bottom: 1.2pt solid #005a32; }
h3 { font-size: 9pt; color: #1b242c; margin: 6pt 0 2pt 0; }
p { margin: 2pt 0 4pt 0; }
.sub { font-size: 8.8pt; color: #4d5c66; margin-bottom: 8pt; }
.badge { display: inline-block; background: #005a32; color: #ffffff; padding: 1.5pt 5pt; font-size: 7.4pt; font-weight: bold; border-radius: 2pt; }
.note { background: #f2f7f4; border-left: 2.5pt solid #005a32; padding: 4pt 7pt; margin: 5pt 0; font-size: 7.8pt; }
.warn { background: #fdf6ec; border-left: 2.5pt solid #c87a00; padding: 4pt 7pt; margin: 5pt 0; font-size: 7.8pt; }
table { width: 100%; border-collapse: collapse; margin: 4pt 0 6pt 0; font-size: 7.4pt; }
th { background: #005a32; color: #ffffff; font-weight: bold; text-align: left; padding: 3pt 4pt; border: 0.5pt solid #005a32; }
td { padding: 2.5pt 4pt; border: 0.5pt solid #c6d0d6; vertical-align: top; }
tr:nth-child(even) td { background: #f8fafb; }
code { font-family: Consolas, monospace; font-size: 7.3pt; background: #eef2f5; padding: 0.5pt 2.5pt; }
th code { background: rgba(255,255,255,0.22); color: #ffffff; padding: 0.5pt 3pt; }
.swatch-g { background: #005a32; color: #ffffff; font-weight: bold; padding: 1pt 4pt; }
.swatch-y { background: #efa800; color: #111111; font-weight: bold; padding: 1pt 4pt; }
.swatch-r { background: #e6007e; color: #ffffff; font-weight: bold; padding: 1pt 4pt; }
.foot { font-size: 7pt; color: #6c7a84; margin-top: 8pt; border-top: 0.5pt solid #d4dde2; padding-top: 3pt; }
.compact td, .compact th { font-size: 6.7pt; padding: 1.9pt 3pt; }
"""

HTML_PAGE1 = """
<!doctype html><html><head><meta charset="utf-8"><style>""" + CSS + """</style></head><body>
<div><span class="badge">PostGlass 0.9.45</span> &nbsp;<span style="color:#556670;font-size:7.6pt;">1:1 纯矢量图件 · 2026 年校核版</span></div>
<h1>中国邮政及 UPU 条码图鉴与编码规范</h1>
<div class="sub">涵盖国内给据邮件条码（YZ/T 0126）、色条印制批号规则、大宗无收据纯条码整版、以及万国邮联 UPU S10 / S8 / S9 国际条码体系</div>

<h2>一、国内给据邮件条码编码规则（YZ/T 0126 · 13 位标准结构）</h2>
<table>
  <tr><th style="width:15%;">前缀号段</th><th style="width:20%;">业务类别</th><th style="width:22%;">细分规则</th><th style="width:22%;">校验与省份码</th><th style="width:21%;">对应单式 / 颜色</th></tr>
  <tr><td><code>XA–XZ</code></td><td>国内挂号信函</td><td><code>XA–XM</code> 邮政营业窗口<br><code>XN–XZ</code> 客户自制专用<br>常用：<code>XA/XB/XC/XD</code>（<code>XB</code> 常见于大宗）</td><td>2位字母 + 8位流水 + 1位校验位(S10 Mod-11) + 2位省码</td><td>邮 1101 甲（墨绿条）<br>挂信大宗（墨绿条）</td></tr>
  <tr><td><code>59...</code></td><td>数字挂号信函</td><td>15 位纯数字签发号段</td><td>已签发数字，不做自动重算</td><td>邮 1101 甲 / 热敏挂号</td></tr>
  <tr><td><code>SA–SZ</code></td><td>国内挂号印刷品</td><td><code>SA–SM</code> 邮政营业窗口<br><code>SN–SZ</code> 客户自制专用<br>常用：<code>SA</code> 营业 / <code>SB</code> 大宗</td><td>2位字母 + 8位流水 + 1位校验位(S10 Mod-11) + 2位省码</td><td>邮 1101 乙（明黄条）<br>挂刷大宗（明黄条）</td></tr>
  <tr><td><code>7...</code></td><td>国内平常信函</td><td>13 位纯数字，按 <code>4-4-4-1</code> 加粗 Arial 分段显示</td><td>Mod-10 (3-1 加权) 校验</td><td>平信条码（40×20mm，无收据）</td></tr>
  <tr><td><code>88...</code></td><td>约投挂号信函</td><td>13 位纯数字，<code>88</code> 开头</td><td>Mod-10 (3-1 加权) 校验</td><td>邮 1101 丙（洋红条，无批号）</td></tr>
  <tr><td><code>PA / KA / KH</code></td><td>普通包裹 / 快包</td><td>13 位字符（或 <code>95–99</code> 开头 13 位纯数字）</td><td>字母段同 S10 Mod-11 + 2位省码</td><td>邮 1106 乙（76×99mm）</td></tr>
  <tr><td><code>10–13 / 50–51</code></td><td>国内标准特快 EMS</td><td>13 位纯数字（国际 EMS 使用 <code>EA–EZ...CN</code>）</td><td>已签发号段同号复打</td><td>邮特 2001（76×100mm）</td></tr>
</table>

<h2>二、色条印制批号三段式编码详解（非邮件单号）</h2>
<div class="note">
  <b>核心结论：</b><code>邮 1101 甲 / 乙</code> 与 <code>挂信大宗 / 挂刷大宗</code> 边条上印刷的文字<b>不是</b>邮件追踪号码，而是承印厂的质量追溯印制批号。结构固定为：<br>
  <b><code>&lt;批号 7位&gt; &nbsp;&lt;3位卷/版号&gt; &nbsp;&lt;6位印厂代码+月日&gt;</code></b>
</div>
<table>
  <tr><th style="width:16%;">单式类型</th><th style="width:15%;">色条与字色</th><th style="width:22%;">实拍示例</th><th style="width:47%;">逐段拆解</th></tr>
  <tr><td>邮 1101 甲<br>（营业挂信）</td><td><span class="swatch-g">墨绿底 · 白字</span></td><td><code>XY12109 062 010628</code><br><i>新版 XC 批次可留空</i></td><td><code>XY</code>=挂信营业，<code>12</code>=年份，<code>109</code>=批号；<code>062</code>=卷/版序号；<code>01</code>=印厂代码，<code>0628</code>=印制月日(6月28日)。</td></tr>
  <tr><td>邮 1101 乙<br>（营业挂刷）</td><td><span class="swatch-y">明黄底 · 黑字</span></td><td><code>SY08013 144 010307</code></td><td><code>SY</code>=挂刷营业，<code>08</code>=年份，<code>013</code>=批号（与包装袋 <code>批号: SY08013</code> 完全一致）；<code>144</code>=卷号；<code>010307</code>=01厂 3月7日印制。</td></tr>
  <tr><td>邮 1101 丙<br>（约投挂号）</td><td><span class="swatch-r">洋红底 · 留空</span></td><td>（无文字）</td><td>实拍全套约投挂号条码边条均为纯色留空，仅印左右两条 <code>88...</code> 邮件号码。</td></tr>
  <tr><td>挂信大宗<br>（无收据）</td><td><span class="swatch-g">墨绿底 · 白字</span></td><td><code>XD11055  275  010603</code></td><td><code>XD</code>=挂信大宗，<code>11</code>=2011年，<code>055</code>=批号（与袋签一致）；<code>275</code>=卷号；<code>010603</code>=01厂 6月3日印制（包装 6月13日）。</td></tr>
  <tr><td>挂刷大宗<br>（无收据）</td><td><span class="swatch-y">明黄底 · 黑字</span></td><td><code>SD12053  024  010628</code></td><td><code>SD</code>=挂刷大宗，<code>12</code>=2012年，<code>053</code>=批号；<code>024</code>=卷号；<code>010628</code>=01厂 6月28日印制。</td></tr>
</table>

<h2>三、国内给据邮件 31 省（区、市）末尾代码表</h2>
<table>
  <tr><th>代码</th><th>省份</th><th>代码</th><th>省份</th><th>代码</th><th>省份</th><th>代码</th><th>省份</th><th>代码</th><th>省份</th><th>代码</th><th>省份</th></tr>
  <tr><td><code>11</code></td><td>北京</td><td><code>12</code></td><td>天津</td><td><code>13</code></td><td>河北</td><td><code>14</code></td><td>山西</td><td><code>15</code></td><td>内蒙古</td><td><code>21</code></td><td>辽宁</td></tr>
  <tr><td><code>22</code></td><td>吉林</td><td><code>23</code></td><td>黑龙江</td><td><code>31</code></td><td>上海</td><td><code>32</code></td><td>江苏</td><td><code>33</code></td><td>浙江</td><td><code>34</code></td><td>安徽</td></tr>
  <tr><td><code>35</code></td><td>福建</td><td><code>36</code></td><td>江西</td><td><code>37</code></td><td>山东</td><td><code>41</code></td><td>河南</td><td><code>42</code></td><td>湖北</td><td><code>43</code></td><td>湖南</td></tr>
  <tr><td><code>44</code></td><td>广东</td><td><code>45</code></td><td>广西</td><td><code>46</code></td><td>海南</td><td><code>50</code></td><td>重庆</td><td><code>51</code></td><td>四川</td><td><code>52</code></td><td>贵州</td></tr>
  <tr><td><code>53</code></td><td>云南</td><td><code>54</code></td><td>西藏</td><td><code>61</code></td><td>陕西</td><td><code>62</code></td><td>甘肃</td><td><code>63</code></td><td>青海</td><td><code>64</code></td><td>宁夏</td></tr>
  <tr><td><code>65</code></td><td>新疆</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>
</table>

<h2>四、大宗无收据纯条码整版规律</h2>
<table>
  <tr><th style="width:20%;">品种</th><th style="width:16%;">是否有收据</th><th style="width:18%;">单枚实寸 (mm)</th><th style="width:16%;">常见整版排布</th><th style="width:30%;">说明与本软件编号</th></tr>
  <tr><td><b>平信条码</b></td><td>无收据</td><td>40.0 × 20.0</td><td>5 列 × 6 行 = 30 枚</td><td>纯白底黑码，<code>4-4-4-1</code> 分段；<code>hd-017</code></td></tr>
  <tr><td><b>挂信大宗条码</b></td><td>无收据</td><td>47.5 × 21.5</td><td>4 列 × 6 行 = 24 枚</td><td><code>信</code> + <code>XB...</code> + 墨绿白字批号条；<code>hd-322</code></td></tr>
  <tr><td><b>挂刷大宗条码</b></td><td>无收据</td><td>55.0 × 21.5</td><td>4 列 × 4 行 = 16 枚</td><td><code>刷</code> + <code>SB...</code> + 明黄黑字批号条；<code>hd-323</code></td></tr>
  <tr><td><b>国际挂号 CN 04</b></td><td>独立无收据</td><td>74.0 × 30.0 / 26.0</td><td>卷装 / 整版不干胶</td><td>收据另填 <code>邮 2102</code> / 大宗清单 <code>邮 2103</code>；<code>hd-048 / 065 / 066</code></td></tr>
</table>

<div class="warn">
  <b>合规与使用说明：</b>本图鉴中列示的所有示例号码（如 <code>XA 7790 5204 5 33</code>、<code>RC 23 833 601 3 CN</code>）仅用于说明编码规则、校验算法与版式校样，<b>不代表邮政实际签发</b>。正式交寄务必使用中国邮政或万国邮联分配的真实业务号段。邮境 PostGlass 为独立开源项目（MIT 协议），非中国邮政或 UPU 官方软件。
</div>
<div class="foot">邮境 PostGlass 0.9.45 · 中国邮政及 UPU 条码图鉴 · 第 1 页（国内规则与批号规范）</div>
</body></html>
"""

HTML_PAGE2 = """
<!doctype html><html><head><meta charset="utf-8"><style>""" + CSS + """</style></head><body>
<div><span class="badge">PostGlass 0.9.45</span> &nbsp;<span style="color:#556670;font-size:7.6pt;">万国邮政联盟 UPU S10 / S8 / S9 国际条码标准</span></div>
<h1>国际及台港澳条码规则与校验算法</h1>
<div class="sub">适用于 CN 04 / CN 05bis / CN 06 / CP 73 / CP 74 / CN 31–36 / CP 83–87 等全部国际与港澳台邮件单式</div>

<h2>一、UPU S10 标准 13 位国际邮件标识符</h2>
<p>结构：<b><code>[2位服务指示码] + [8位流水数字] + [1位校验位] + [2位ISO国码]</code></b>（如中国发出的挂号函件：<code>RC 23 833 601 3 CN</code>，底部撕联采用加宽间距 <code>RC&nbsp;&nbsp;23 833 601&nbsp;&nbsp;3&nbsp;&nbsp;&nbsp;CN</code>）。</p>
<table>
  <tr><th style="width:16%;">前缀范围</th><th style="width:24%;">邮件类别（UPU S10）</th><th style="width:22%;">中国邮政实际使用说明</th><th style="width:18%;">对应条码签</th><th style="width:20%;">标准底色与特征</th></tr>
  <tr><td><code>RA–RZ</code></td><td>国际挂号函件 / 小包<br>(Registered)</td><td>全部 26 组均属标准范围；中国邮政除常见 <code>RR</code> 外，广泛使用 <code>RA/RB/RC/RD/RE…RR</code> 及后续 <code>RS–RZ</code>（<code>RZ</code> 等可按双边协议分配）</td><td>CN 04 (<code>hd-048</code>)<br>UPU CN 04 (<code>hd-065/066</code>)</td><td>白底、红色大号 <b>R</b>、一粗一细两道红横线、双联含虚线可撕副联</td></tr>
  <tr><td><code>LA–LZ</code></td><td>可追踪平邮函件 / e邮宝<br>(Tracked)</td><td>非挂号但提供扫描追踪节点（如国际跟踪小包、e邮宝）</td><td>CN 05bis (<code>hd-067</code>)<br>2025 版 (<code>hd-104/105/106</code>)</td><td>白底蓝/黑 <b>TRACKED</b> 盾标</td></tr>
  <tr><td><code>VA–VZ</code></td><td>国际保价函件<br>(Insured Letter)</td><td>声明价值保价函件</td><td>CN 06 (<code>hd-068</code>)</td><td>粉红底纸（<code>#FADADD</code>），红/黑 <b>V</b>，条码区保白底</td></tr>
  <tr><td><code>CA–CZ</code></td><td>国际普通/保价包裹<br>(Parcel Post)</td><td>2kg 以上包裹（含 <code>CP 72 / CP 73 / CP 74</code>）</td><td>CP 73 (<code>hd-092</code>)<br>CP 74 (<code>hd-093</code>)</td><td>CP 73 白底 <b>C</b>；CP 74 粉红底 <b>V</b></td></tr>
  <tr><td><code>EA–EZ</code></td><td>国际特快专递<br>(EMS)</td><td>中国邮政国际 EMS（如 <code>EE...CN</code>、<code>CT...CN</code>）</td><td>EMS 国际发递单 (<code>hd-268</code>)</td><td>多联复写详情单</td></tr>
  <tr><td><code>UA–UZ</code></td><td>不可全追踪普通函件<br>(Untracked)</td><td>仅用于海关电子数据与航空安检可视</td><td>（一般配 CN 22）</td><td>—</td></tr>
</table>

<h2>二、校验位算法（精确实现于 src/barcode.cpp）</h2>
<table>
  <tr><th style="width:24%;">算法名称</th><th style="width:24%;">适用号段</th><th style="width:52%;">计算公式与边界规则</th></tr>
  <tr><td><b>UPU S10 Mod-11</b></td><td>全部 <code>RA–RZ</code>、<code>EA–EZ</code>、<code>VA–VZ</code>、<code>CA–CZ</code>，以及国内 <code>XA–XZ</code> / <code>SA–SZ</code> / <code>PA/KA/KH</code></td><td>取 8 位流水数字 <code>d1..d8</code>，按固定权重 <b><code>[8, 6, 4, 2, 3, 5, 9, 7]</code></b> 加权求和：<br><code>S = Σ(di × wi)</code>，<code>C = 11 - (S mod 11)</code>。<br>特殊映射：<b>若 <code>C = 10</code> 则校验位取 <code>0</code>；若 <code>C = 11</code> 则取 <code>5</code></b>。<br>示例（<code>RC23833601?CN</code>）：<code>2×8+3×6+8×4+3×2+3×3+6×5+0×9+1×7 = 118</code>；<code>118 mod 11 = 8</code>；<code>C = 11 - 8 = 3</code> → <code>RC 23 833 601 3 CN</code>。</td></tr>
  <tr><td><b>Mod-10 (3-1 加权)</b></td><td>国内平信 <code>7...</code>（13位）、约投挂号 <code>88...</code>（13位）、ITF-14</td><td>从右向左对前 12 位交替乘以 <b><code>3, 1, 3, 1...</code></b> 求和得 <code>S</code>，校验位 <code>C = (10 - (S mod 10)) mod 10</code>。</td></tr>
  <tr><td><b>Code 128 动态切换</b></td><td>所有一维条码（CN 04 / 邮 1101 / 邮 1106 / 平信 / 大宗）</td><td>动态规划自动在 Code Set A / B / C 间切换以最短码宽实现高密度扫码，确保 400 DPI 与实体热敏/激光打印机高识读率。</td></tr>
</table>

<h2>三、UPU 总包路单（S8 · 20 位）与袋牌（S9 · 29 位）编码结构</h2>
<table>
  <tr><th style="width:14%;">标准</th><th style="width:12%;">长度</th><th style="width:44%;">字段分段构成（程序支持用 <code>/</code> 分隔快捷录入）</th><th style="width:30%;">示例与对应单式</th></tr>
  <tr><td><b>S8</b><br>Dispatch ID</td><td>20 位</td><td><code>原寄互换局(6位字母)</code> + <code>寄达互换局(6位字母)</code> + <code>运输方式(A/B/C)</code> + <code>邮件类别(2位)</code> + <code>年份末位(1位)</code> + <code>总包号(4位补零)</code></td><td><code>CHZRHAAUSYDLACP60117</code><br>CN 31 / CN 32 / CP 87 (<code>hd-123/124/125</code>)</td></tr>
  <tr><td><b>S9</b><br>Receptacle ID</td><td>29 位</td><td><code>S8(20位)</code> + <code>袋号(3位补零)</code> + <code>尾袋标志(0/1)</code> + <code>挂号标志(0/1)</code> + <code>重量(千克×10，4位补零)</code></td><td><code>CNNKGAGBCVTABCN60117001110035</code><br>CN 34–36 / CP 83–85 / 邮 2221-CP 85</td></tr>
</table>

<h2>四、常用码制与实体打印建议</h2>
<ul>
  <li><b>静区与缩放：</b>条码打印必须锁定 <b>100% 原尺寸输出</b>，切勿开启驱动“适合页面”。左右静区需保留至少 1.5–3.0 mm 纯白底；彩底单式（如 CN 06 / CP 74 粉红底）合成打印时程序自动在条码区保留纯白底。</li>
  <li><b>竖排条码撕裂线：</b><code>邮 1101 甲/乙/丙</code> 模切虚线位于 <b>x = 75.80 mm</b>，清晰分隔左侧收据联（含窄边单号与竖排 <code>邮件/编号</code>）与右侧条码粘贴联（完整可扫条码与色条）。</li>
  <li><b>推荐介质：</b>平信/挂信/挂刷/CN 04 条码签使用 <b>75–80 g/m² 铜版不干胶或三防热敏不干胶</b>；<code>邮 1101</code> 背面可留空或打印查询二维码（默认 <code>http://yjcx.chinapost.com.cn/</code>）。</li>
  <li><b>批量拼版：</b>软件「纸张与拼版设置」支持 A4/A3/自定义大纸按行列、间距、裁切线自动拼版；连号模式自动计算每一位校验码。</li>
</ul>

<div class="foot">邮境 PostGlass 0.9.45 · 中国邮政及 UPU 条码图鉴 · 第 2 页（国际标准与校验算法）</div>
</body></html>
"""


def build_page3_html(rows: list[tuple[str, str, str, str, str]]) -> str:
    trs = "\n".join(
        f"<tr><td><code>{fid}</code></td><td>{name}</td><td>{size}</td><td>{mat}</td><td>{note}</td></tr>"
        for fid, name, size, mat, note in rows
    )
    return (
        """<!doctype html><html><head><meta charset="utf-8"><style>"""
        + CSS
        + """</style></head><body>
<div><span class="badge">PostGlass 0.9.45</span> &nbsp;<span style="color:#556670;font-size:7.6pt;">全品类条码及含条码单式规格总表</span></div>
<h1>条码单式物理规格、纸质材质与拼版总表</h1>
<div class="sub">本表列出本图鉴后续 1:1 纯矢量图版的全部条码相关单式（共 """
        + str(len(rows))
        + """ 款），每张图版均按物理毫米尺寸 1:1 输出。</div>
<table class="compact">
  <tr><th style="width:9%;">编号</th><th style="width:30%;">单式名称</th><th style="width:13%;">物理尺寸 (mm)</th><th style="width:27%;">推荐纸质材质</th><th style="width:21%;">码制 / 号段</th></tr>
  """
        + trs
        + """
</table>
<div class="note">
  <b>图鉴阅读说明：</b>第 4 页起为 <b>1:1 实寸矢量图版</b>。重点条码签（<code>hd-017 / 018 / 020 / 022 / 048 / 322 / 323</code>）先展示<b>实填 400 DPI 可扫样例</b>（含 <code>XD</code>/<code>SF</code> 新前缀与色条批号对比、背面二维码），再展示其余国际/包裹/总包/热敏条码单式。
</div>
<div class="foot">邮境 PostGlass 0.9.45 · 中国邮政及 UPU 条码图鉴 · 第 3 页（规格总表）</div>
</body></html>"""
    )


FONT_ARCHIVE = pymupdf.Archive(r"C:\Windows\Fonts")


def render_html_page(doc: pymupdf.Document, html: str) -> None:
    page = doc.new_page(width=595.28, height=841.89)  # A4 portrait
    rect = pymupdf.Rect(30, 26, 565.28, 816)
    page.insert_htmlbox(rect, html, archive=FONT_ARCHIVE)


def collect_barcode_forms() -> list[tuple[Path, dict]]:
    ui = (REPO / "src" / "ui.cpp").read_text("utf8").split("constexpr AtlasAlias atlasAliases[] = {")[1].split("};")[0]
    aliases = dict(re.findall(r'\{"([^"]+)",\s*"([^"]+)"\}', ui))
    items = []
    for p in sorted((REPO / "atlas").glob("*.cpform")):
        d = json.loads(p.read_bytes())
        if d["id"] in aliases or d.get("catalog", {}).get("merged_into"):
            continue
        has_bc = any(n.get("type") in ("barcode", "datamatrix") for n in d.get("fill_layer", []))
        if has_bc or d["id"] in ("hd-017", "hd-018", "hd-020", "hd-022", "hd-048", "hd-322", "hd-323", "hd-318", "hd-319"):
            items.append((p, d))
    return items


def main() -> None:
    REL.mkdir(parents=True, exist_ok=True)
    for d in (VEC, PNG_DIR):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    bc_forms = collect_barcode_forms()
    print(f"Collected {len(bc_forms)} barcode forms.")

    # Export blank 1:1 vector PDFs for all barcode forms
    manifest = VEC / "_manifest.txt"
    lines = []
    for idx, (p, d) in enumerate(bc_forms, 1):
        lines.append(f"{idx:03d}_{d['id']}\t{str(p.relative_to(REPO)).replace('/', '\\')}")
    manifest.write_text("\n".join(lines), "utf8")
    res = subprocess.run([str(CHECKER), "--export-batch", str(manifest), str(VEC)], cwd=str(REPO))
    if res.returncode != 0:
        sys.exit(res.returncode)

    # Build clean spec table rows for Page 3 (explicit names, zero repeated prefixes or truncation)
    EXPLICIT_NAMES = {
        "hd-086": "UPU CN 34 国际函件总包袋牌（水陆 Surface）",
        "hd-087": "UPU CN 35 国际函件总包袋牌（航空 Airmail）",
        "hd-088": "UPU CN 36 国际函件总包袋牌（空运水陆路 SAL）",
        "hd-094": "UPU CP 83 国际包裹总包袋牌（水陆 Surface · 赭黄）",
        "hd-095": "UPU CP 84 国际包裹总包袋牌（航空 Airmail · 赭黄）",
        "hd-096": "UPU CP 85 国际包裹总包袋牌（空运水陆路 SAL · 赭黄）",
        "hd-106": "UPU Art. 18-102 / CN 05bis 2025 英文版 TRACKED 盾标",
        "hd-120": "UPU CN 22 报关签条（2025 修订版）",
        "hd-272": "邮 2221-CP 85 国际空运水陆路包裹袋牌（S9 条码）",
    }
    rows = []
    for _, d in bc_forms:
        fid = d["id"]
        if fid in EXPLICIT_NAMES:
            name = EXPLICIT_NAMES[fid]
        else:
            name = d["name"].split("·")[0].strip()
            # Remove duplicated leading codes like "UPU CN 22 报关单 CN 22 ..." -> keep concise unique form
            name = re.sub(r"^(UPU\s+[A-Z]+\s+\d+)\s+[^\s]+\s+\1", r"\1", name)
            name = re.sub(r"\s{2,}", " ", name).strip()
        w, h = float(d["paper"]["width"]), float(d["paper"]["height"])
        mat = d.get("paper_material", "按原件规格")
        rules = sorted({n.get("postal_rule", n.get("symbology", "")) for n in d.get("fill_layer", []) if n.get("type") in ("barcode", "datamatrix")})
        rows.append((fid, name, f"{w:.1f} × {h:.1f}", mat, " / ".join(r for r in rules if r) or "Code 128"))

    merged = pymupdf.open()
    toc = [[1, "一、编码规则与规格总表", 1]]
    render_html_page(merged, HTML_PAGE1.replace("0.9.45", VER))
    toc.append([2, "国内规则、色条批号与 31 省码", 1])
    render_html_page(merged, HTML_PAGE2.replace("0.9.45", VER))
    toc.append([2, "UPU S10/S8/S9 与校验位算法", 2])
    render_html_page(merged, build_page3_html(rows).replace("0.9.45", VER))
    toc.append([2, f"条码单式物理规格总表（{len(rows)} 款）", 3])

    png_count = 0

    def add_pdf(pdf_path: Path, title: str, png_name: str, level: int = 2) -> None:
        nonlocal png_count
        if not pdf_path.exists():
            return
        src = pymupdf.open(pdf_path)
        toc.append([level, title, merged.page_count + 1])
        merged.insert_pdf(src)
        pix = src[0].get_pixmap(dpi=300)
        pix.save(PNG_DIR / f"{png_name}.png")
        png_count += 1
        src.close()

    # Also render the 3 reference pages as PNG for the PNG zip
    for pno in range(3):
        merged[pno].get_pixmap(dpi=200).save(PNG_DIR / f"00_规则页_{pno+1}.png")
        png_count += 1

    toc.append([1, "二、重点条码实填 1:1 可扫样张", merged.page_count + 1])
    filled_specs = [
        ("017-full.pdf", "hd-017 平信条码 40×20mm（7000 7402 1265 1）", "01_hd-017_平信条码_实填"),
        ("018-full.pdf", "hd-018 邮 1101 甲 墨绿条批号（XA + XY12109）", "02_hd-018_邮1101甲_批号版"),
        ("018-xc.pdf", "hd-018 邮 1101 甲 新prefix纯绿（XD 留空批号）", "03_hd-018_邮1101甲_XD纯绿"),
        ("018-back.pdf", "hd-018 邮 1101 甲 背面（切缝+查询二维码）", "04_hd-018_邮1101甲_背面"),
        ("020-full.pdf", "hd-020 邮 1101 乙 明黄条批号（SA + SY08013）", "05_hd-020_邮1101乙_批号版"),
        ("020-sf.pdf", "hd-020 邮 1101 乙 新prefix验证（SF + SY08013）", "06_hd-020_邮1101乙_SF版"),
        ("020-back.pdf", "hd-020 邮 1101 乙 背面（切缝+查询二维码）", "07_hd-020_邮1101乙_背面"),
        ("022-full.pdf", "hd-022 邮 1101 丙 约投挂号（8810120728152 纯红条）", "08_hd-022_邮1101丙_约投"),
        ("022-back.pdf", "hd-022 邮 1101 丙 背面（注意事项+二维码）", "09_hd-022_邮1101丙_背面"),
        ("322-full.pdf", "hd-322 挂信大宗 47.5×21.5mm（XB + XD11055）", "10_hd-322_挂信大宗_实填"),
        ("323-full.pdf", "hd-323 挂刷大宗 55.0×21.5mm（SB + SD12053）", "11_hd-323_挂刷大宗_实填"),
        ("048-full.pdf", "hd-048 CN 04 国际挂号双联 74×30mm（RC 23 833 601 3 CN）", "12_hd-048_CN04_实填"),
    ]
    for fn, title, png_name in filled_specs:
        add_pdf(QA / fn, title, png_name, 2)

    toc.append([1, "三、国内及包裹/EMS 条码原版（1:1 矢量）", merged.page_count + 1])
    intl_started = False
    for idx, (_, d) in enumerate(bc_forms, 1):
        fid = d["id"]
        if fid in ("hd-017", "hd-018", "hd-020", "hd-022", "hd-048", "hd-322", "hd-323"):
            continue
        grp = d.get("catalog", {}).get("group", "domestic")
        if grp == "international" and not intl_started:
            intl_started = True
            toc.append([1, "四、国际及 UPU 条码与路单（1:1 矢量）", merged.page_count + 1])
        stem = f"{idx:03d}_{fid}"
        short = re.sub(r'[\\/:*?"<>|\s]+', "_", d["name"].split("·")[0].strip())[:24]
        add_pdf(VEC / f"{stem}-front.pdf", f"{fid} {d['name'].split('·')[0].strip()[:36]}", f"plate_{fid}_{short}_front", 2)
        if (VEC / f"{stem}-back.pdf").exists():
            add_pdf(VEC / f"{stem}-back.pdf", f"{fid}（背面）", f"plate_{fid}_{short}_back", 3)

    merged.set_toc(toc)
    merged.subset_fonts()
    out_pdf = REL / f"PostGlass-{VER}-Barcode-Atlas-60p.pdf"
    merged.save(out_pdf, garbage=4, deflate=True)
    pages = merged.page_count
    merged.close()

    out_zip = REL / f"PostGlass-{VER}-Barcode-Atlas-PNG.zip"
    if out_zip.exists():
        out_zip.unlink()
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted(PNG_DIR.glob("*.png")):
            zf.write(f, f.name)

    shutil.rmtree(VEC, ignore_errors=True)
    shutil.rmtree(PNG_DIR, ignore_errors=True)
    print(f"Saved barcode atlas PDF: {out_pdf.name} ({pages} pages, {out_pdf.stat().st_size/1024/1024:.2f} MB)")
    print(f"Saved barcode atlas PNG zip: {out_zip.name} ({png_count} PNGs, {out_zip.stat().st_size/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
