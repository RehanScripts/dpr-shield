"""Create the fictional sample DPRs. Sample 1 has planted errors, sample 2 has a site risk, sample 3 is clean.

    python scripts/make_samples.py
"""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
for n, f in (("DV", "DejaVuSans.ttf"), ("DVB", "DejaVuSans-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(n, ROOT / "backend/app/assets" / f))
P = ParagraphStyle("p", fontName="DV", fontSize=9.5, leading=14.5, spaceAfter=7)
H = ParagraphStyle("h", fontName="DVB", fontSize=12.5, leading=17, spaceBefore=10, spaceAfter=6)
T = ParagraphStyle("t", fontName="DVB", fontSize=19, leading=26, spaceAfter=10)


def build(name, title, blocks):
    def foot(c, d):
        c.setFont("DV", 7.5)
        c.setFillColor(colors.grey)
        c.drawString(20 * mm, 11 * mm, "Sample document. Fictional project, created to test DPR Shield.")
        c.drawRightString(190 * mm, 11 * mm, str(d.page))

    story = [Paragraph("Detailed Project Report", H), Paragraph(title, T)]
    for b in blocks:
        if b == "break":
            story.append(PageBreak())
        elif isinstance(b, list):
            t = Table([[Paragraph(str(c), ParagraphStyle("c", fontName="DVB" if i == 0 or "otal" in str(r[0]) + str(r[1]) else "DV", fontSize=8.5, leading=11, alignment=2 if j and i and str(c).replace(",", "").replace(".", "").isdigit() else 0))
                        for j, c in enumerate(r)] for i, r in enumerate(b)], hAlign="LEFT",
                      colWidths=[12 * mm, 88 * mm, 40 * mm] if len(b[0]) == 3 else [10 * mm, 66 * mm, 16 * mm, 22 * mm, 26 * mm, 30 * mm])
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9eeea"))]))
            story += [t, Spacer(1, 9)]
        elif b.startswith("# "):
            story.append(Paragraph(b[2:], H))
        else:
            story.append(Paragraph(b, P))
    SimpleDocTemplate(str(ROOT / "samples" / name), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                      title=title, author="DPR Shield sample").build(story, onFirstPage=foot, onLaterPages=foot)


build("1_water_supply_with_errors.pdf", "Greater Mawkyrwat Rural Water Supply Scheme, Meghalaya", [
    "# 1. Executive summary",
    "The objective of the scheme is to provide piped drinking water to 38 villages around Mawkyrwat in South West Khasi Hills district, Meghalaya. The scheme will serve 42,600 people in 7,850 rural households through tap connections.",
    "The total project cost is ₹48.60 crore. The project will be completed in 24 months from the date of sanction. The Public Health Engineering Department currently supplies only 22 litres per person per day, which falls to 9 litres in February and March.",
    "The implementing agency is the Public Health Engineering Department, Government of Meghalaya.",
    "# 2. Site and location",
    "The intake is proposed on the Umngi stream. The intake site is at latitude 26.3712 N, longitude 92.6841 E. The treatment plant needs 1.8 hectares and the four reservoirs need 0.6 hectares.",
    "Land acquisition for the treatment plant is pending with the District Council. The approach track to the intake requires the diversion of 3.2 hectares of forest land. The forest clearance application will be submitted after administrative approval.",
    "# 3. Technical design",
    "The scheme is designed as per the CPHEEO manual for a design population of 58,000 in 2056. The design period is 30 years. Raw water will be lifted through a head of 164 metres to a treatment plant of 4.2 MLD capacity. The gravity main is 21.4 km long.",
    "break",
    "# 4. Cost estimate",
    "Rates are taken from the PHED Schedule of Rates. The abstract of cost is given below. All amounts are in ₹ crore.",
    [["Sl.", "Item", "Amount (₹ crore)"], ["1", "Intake, raw water pumping and rising main", "9.40"], ["2", "Water treatment plant, 4.2 MLD", "8.75"],
     ["3", "Clear water reservoirs", "5.20"], ["4", "Gravity main and distribution network", "17.35"], ["5", "Household tap connections", "3.10"],
     ["6", "Land acquisition", "1.45"], ["7", "GST", "1.95"], ["", "Total", "48.60"]],
    "The estimate includes ₹0.85 crore for the environment management plan.",
    "# 5. Funding",
    "The central share is ₹43.74 crore (90%) and the state share is ₹3.86 crore (10%).",
    "The estimated cost of the project is ₹46.80 crore after excluding departmental charges.",
    "# 6. Implementation schedule",
    "The work will be executed in four phases. The project duration is 30 months, including two working seasons. Heavy rain during the monsoon stops excavation between June and September.",
    "# 7. Operation and maintenance",
    "Operation and maintenance will be looked after once the scheme is commissioned. A water tariff is under discussion.",
    "# 8. Expected outcome",
    "Every household will receive 55 litres per person per day. The time women spend collecting water will fall. The project will create employment for local people during construction.",
])

build("2_link_road_near_park.pdf", "Upgradation of the Bokakhat to Dhansirimukh Link Road, Assam", [
    "# 1. Executive summary",
    "The project aims to upgrade 14.6 km of single-lane road between Bokakhat and Dhansirimukh in Golaghat district, Assam, to an intermediate lane with paved shoulders. The road serves 31 villages and 68,400 people. It is closed for about 40 days each year because of flooding.",
    "The total project cost is ₹86.40 crore. The project will be completed in 30 months.",
    "The implementing agency is the Public Works (Roads) Department, Assam.",
    "# 2. Location",
    "The road starts at latitude 26.6402 N, longitude 93.5986 E, near Bokakhat town. A satellite image of the alignment is enclosed at Annexure 2.",
    "The existing right of way is 12 metres and is owned by the Public Works Department. The land is free of encumbrance. No private land is needed.",
    "# 3. Technical design",
    "The pavement is designed as per IRC:37 for 20 MSA. Embankment height follows a design flood of 50 years return period. Three minor bridges are designed for seismic loads as per IRC:SP:114.",
    "# 4. Environment",
    "The Environmental Impact Assessment records that the alignment runs close to an elephant movement corridor. The environmental clearance has been applied for and is pending with the state authority.",
    "break",
    "# 5. Cost estimate",
    "Unit costs follow the Assam PWD Schedule of Rates 2025-26. All amounts are in ₹ lakh.",
    [["Sl.", "Item", "Quantity", "Rate", "Unit", "Amount (₹ lakh)"], ["1", "Earthwork in embankment", "14.6", "118.00", "km", "1722.80"], ["2", "Granular sub-base and base", "14.6", "146.00", "km", "2131.60"],
     ["3", "Bituminous surfacing", "14.6", "92.00", "km", "1343.20"], ["4", "Minor bridges", "3", "420.00", "no", "1260.00"], ["5", "Drainage and protection", "14.6", "44.00", "km", "642.40"]],
    "Provisions are added to the works above to arrive at the project cost. Amounts are in ₹ lakh.",
    [["Sl.", "Head", "Amount (₹ lakh)"], ["1", "Civil works", "7100.00"], ["2", "Contingency at 3%", "213.00"], ["3", "O&amp;M for four years after completion", "290.00"],
     ["4", "CGST and SGST on taxable items", "987.00"], ["5", "Project evaluation", "50.00"], ["", "Total", "8640.00"]],
    "The economic analysis gives an EIRR of 14.8% over 20 years.",
    "# 6. Funding",
    "The project is proposed for 100% central funding. The road is not covered under any other scheme.",
    "# 7. Implementation schedule",
    "The project duration is 30 months with quarter-wise milestones in Annexure 5. Earthwork is stopped during the monsoon from June to September.",
    "# 8. Monitoring and maintenance",
    "Progress will be monitored quarterly by the State Level Empowered Committee. After four years the Public Works Department will maintain the road from its annual maintenance grant.",
    "# 9. Outcomes",
    "Key performance indicators are travel time (baseline 62 minutes, target 28 minutes) and closure days (baseline 40, target 5). The project supports SDG 9 and SDG 11 and creates 2.1 lakh person-days of work.",
    "Risks include flooding and a late clearance. Mitigation measures are raised embankments and an early application.",
])

build("3_health_centre_complete.pdf", "Upgradation of Kumarghat Community Health Centre, Tripura", [
    "# 1. Project profile",
    "The objective of the project is to upgrade the 30-bed Community Health Centre at Kumarghat in Unakoti district, Tripura, to a 100-bed hospital with maternity, trauma and dialysis units. The hospital will serve 1,64,000 people, of whom 71% belong to Scheduled Tribe and Scheduled Caste households.",
    "The total project cost is ₹62.50 crore. The project will be completed in 24 months.",
    "The implementing agency is the Health and Family Welfare Department, Government of Tripura.",
    "# 2. Site",
    "The site is at latitude 24.1602 N, longitude 92.0338 E, next to the existing centre in Kumarghat. A satellite image of the site is enclosed at Annexure 1. The land measures 2.4 hectares, is owned by the Health Department and is free of all encumbrance.",
    "# 3. Technical design",
    "The building is designed as per the National Building Code and IS 1893 for earthquake loads. Hospital planning follows the Indian Public Health Standards. The design was vetted by NIT Agartala in August 2026.",
    "# 4. Clearances",
    "The environmental clearance was granted on 14 July 2026. No forest land is involved. The building plan was approved by the Town and Country Planning office. An environment management plan covers biomedical waste.",
    "break",
    "# 5. Cost estimate",
    "Unit costs follow the Tripura PWD Schedule of Rates 2026. All amounts are in ₹ crore.",
    [["Sl.", "Item", "Amount (₹ crore)"], ["1", "Civil works", "31.20"], ["2", "Electrical, water and sanitary works", "6.80"], ["3", "Medical equipment", "11.40"],
     ["4", "Contingency at 3%", "1.48"], ["5", "O&amp;M for four years after completion", "3.60"], ["6", "CGST and SGST", "7.72"], ["7", "Project evaluation", "0.30"], ["", "Total", "62.50"]],
    "The estimate includes ₹0.30 crore for an evaluation at completion.",
    "# 6. Funding",
    "The project is proposed for 100% central funding under PM-DevINE 2.0. A non-duplication certificate from the state Planning Department is enclosed. The proposal was recommended by the SLEC on 3 September 2026.",
    "# 7. Implementation schedule",
    "The project duration is 24 months with dated milestones in Annexure 4. Roofing and external works are planned outside the monsoon.",
    "# 8. Monitoring, maintenance and sustainability",
    "A third-party agency will monitor progress quarterly with geo-tagged photographs. The sustainability plan funds upkeep from user charges and the state health budget. After four years the Health and Family Welfare Department will maintain the hospital.",
    "# 9. Outcomes",
    "The output-outcome framework sets a baseline and target for each indicator. Institutional deliveries rise from 58% to 85% and referrals to Agartala fall from 34 to 12 a day. The project supports SDG 3 and creates 1.6 lakh person-days of work.",
    "The site is mapped on the PM Gati Shakti portal. The benefit-cost ratio is 1.42 at a 10% discount rate. The main risks are late equipment delivery and staff vacancies. Mitigation measures are early tendering and a recruitment plan approved by the state.",
])
print("Wrote", *sorted(p.name for p in (ROOT / "samples").glob("*.pdf")))
