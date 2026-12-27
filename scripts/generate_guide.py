from labscan.data.child_ranges import DEFAULTS
from labscan.data.lab_export import FIELDS
from pathlib import Path
from html import escape

def guide(dest):
    sections=[]
    for section in (Path(__file__).resolve().parents[1] / 'docs' / 'LabScan9.8说明.md').read_text(encoding='utf8').split('## ')[1:]:
        title,*lines=section.strip().splitlines()
        if title=='单张追加': continue
        sections.append('<h2>'+escape(title)+'</h2>'+''.join('<p>'+escape(line)+'</p>' for line in lines if line))
    limits=''.join(f'<tr><td>{name}</td><td>{code}</td><td>{unit}</td><td>{str(lo)+" – "+str(hi) if lo is not None else "手动填写"}</td></tr>'
        for code,name,*_ in FIELDS for unit,lo,hi in [DEFAULTS[code]])
    dest.write_text("""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>LabScan 9.8 操作指南与核对说明</title>
<style>body{background:#f2f6f7;color:#193448;font:16px/1.75 "Microsoft YaHei",sans-serif;margin:0}main{max-width:920px;margin:auto;padding:36px 6%;background:white}h1,h2{line-height:1.4}h2{border-top:1px solid #dae5e7;padding-top:24px;margin-top:35px}a,b,small{color:#006958}a{margin-right:22px}table{border-collapse:collapse;width:100%;font-size:15px}td,th{border:1px solid #dbe5e8;text-align:left;padding:9px}th{background:#15465a;color:white}tr:nth-child(odd){background:#f3f8fa}tr{break-inside:avoid}aside{padding:16px;background:#e6f5ef;border-radius:10px}strong{color:#962742}h2{break-after:avoid}@media print{main{padding:0}nav{display:none}}</style>
<main><small>LABSCAN　/　9.8　　Windows x64　·　本机离线</small>
<h1>检验照片提取操作指南</h1>
<nav><a href="#start">快速上手</a><a href="#review">核对原因</a><a href="#tips">扫描与快捷键</a><a href="#limits">阈值表</a><a href="#remove">卸载</a></nav>
<h2 id="start">从照片到 Excel</h2>
<ol><li>双击 LabScan98.exe 或已创建的快捷方式。按 F1 可进入新手教程，最后一步使用模拟数据练习。</li>
<li>每次处理一位患者。血常规与生化照片分开放入对应入口。每类首次导入至少一张完整日期表头。同一时间窗口内只上下滚动，可乱序多选、重叠拍摄。</li>
<li>点“扫描”。后续点“追加扫描”。无表头续图仅在日期列完全一致时确认沿用。左右滚动或更改列布局后，请另起一批并带上新表头。切换患者、恢复工作记录或修正日期后需重新提供相应表头。</li>
<li>先检查首末日期、列数和复查选择。选中日期后点“血气分析”，手填 HCO₃⁻ 并确认。点红格查看来源，用“原图对照”检查日期、单位、数值和小数点。</li>
<li>点“复制全部结果”，在 Excel 中选中首个日期单元格后粘贴，或点“导出 Excel”保存新文件。按自然日每行一天，含日期共 31 列。尚有提醒时允许继续，未解决的冲突或未选定的复查可能输出 -。</li>
<li>要稍后继续，点“保存记录”。默认不附图，选择附图时逐张预览脱敏结果。请在原电脑同一 Windows 账户下打开 .labscan。切换患者前先粘贴或保存。Excel 文件未加密。</li></ol>
<aside>仅处理获准使用的研究资料。请勿将含身份信息的照片或导出文件放在共享目录。识别可能错列、漏读或误判小数点，即使没有红格也应抽查原图。</aside>
<h2 id="review">为什么需要核对</h2>
<table><tr><th>标记</th><th>触发条件</th><th>如何处理</th></tr>
<tr><td><strong>？ 存疑</strong></td><td>识别置信分低于 0.90 或经过不确定的重读，同时读数超出设定阈值，或因单位不符、比较符、科学计数法等无法直接比较。</td><td>对照原图确认单位与小数点。正确则确认，错误则改好再确认。不要为了通过阈值修改真实读数。</td></tr>
<tr><td><strong>! 冲突</strong></td><td>同一报告同一指标的重叠照片或不同识别结果不一致，或没有唯一有效读数。</td><td>切换候选来源，检查图片，采用图中值或手动输入并确认。无法核实请保留缺失。</td></tr>
<tr><td><strong>择 复查</strong></td><td>同一天同类报告有多份，无法确认是同一份报告。整组标记，队列按组跳转。</td><td>比较时间与来源，点击“选用整份”。只有确定是同一次检验的互补照片才用“补充同份”。选择整份可能使另一份独有的指标留空。</td></tr>
<tr><td><strong>缺 漏扫？</strong></td><td>该指标在全部日期中至少一半有值，其余未确认的空格可能漏扫或尚未导入。清晰空白、已确认缺失、未选复查及冲突另行处理。</td><td>查相邻列或追加照片。有值则补录，确实没有则点“确认缺失”。虚线框只表示估算位置。</td></tr>
<tr><td><strong>查 误扫？</strong></td><td>至少一半日期缺失，少数扫描值可能来自其他行、参考范围或图标。手填及已确认值不重复提醒。</td><td>核对项目英文、日期和原图。正确则确认，误扫则改为 - 后确认。罕见检查也可能是真实记录。</td></tr></table>
<p>按当前患者全部自然日计数，0 是有效值。恰好一半有值时两种规则均适用。全部为空不触发比例提醒。调整或追加后自动重算。</p>
<h2>其他提醒与例外</h2>
<p><b>日期置信度低、表头不一致、日期间距异常</b>　表头换行、裁切或横向滚动可能造成错列。检查原图，必要时用“改日期”或重新分批导入。改日期不会自动移动手填的血气数据。</p>
<p><b>缺少格线、列距不符、无法定位</b>　程序可能按表头暂配或跳过不匹配照片。检查首尾列、拍摄角度与表格缩放，补拍包含完整表头和读数的清晰照片。</p>
<p><b>未读到文字、没有匹配项、只有表头</b>　检查检验类别、英文代码、清晰度及图片范围。仅记住表头时可继续追加对应续图。参考区间不能当作结果。</p>
<p><b>区间内、图像空白、已核对、手填</b>　分别表示存疑值通过宽松筛选、定位区域清晰无可见笔画、用户已确认、手工录入。均不能证明数据一定正确。</p>
<p><b>负号与项目映射</b>　本项目按非负值约定删除前导负号，保留科学计数法的指数负号，不适用于允许负值的项目。AA 列为 RDW-SD，AC 列按样图匹配 MXD 或 MXD%，旧记录 MONO% 不转填。缺失使用单独的 -。</p>
<div id="tips"></div>"""+''.join(sections)+"""<h2 id="limits">默认识别核对阈值</h2><p>用于筛查识别错误，不用于临床判断。点击“识别核对阈值”查看本机实际设置。照片无单位时按项目默认单位处理。</p>
<table><tr><th>指标</th><th>代码</th><th>单位</th><th>核对区间</th></tr>"""+limits+"""</table>
<h2 id="remove">安装与卸载</h2><p>在安装向导中选择一个有写入权限的独立文件夹，按需勾选快捷方式。不要覆盖旧版免安装文件夹。保存工作并关闭 LabScan 后，双击安装目录中的“卸载 LabScan 9.8”，按 Windows 提示确认。也可从 Windows 设置中的已安装应用卸载。单独保存的照片、Excel、工作记录和用户偏好不会由此清除。</p></main></html>""",encoding='utf8')

