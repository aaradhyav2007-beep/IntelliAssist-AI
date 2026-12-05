from io import BytesIO

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

SOLAR = "Sample - Greenfield Solar Microgrid Study.pdf"
HANDBOOK = "Sample - Northwind Employee Handbook.docx"
FEEDBACK = "Sample - Brightcart Customer Feedback Q3.txt"

SAMPLES = [
    {"name": SOLAR, "title": "Greenfield Solar Microgrid Feasibility Study (fictional sample)", "sections": [
        ("Overview", "Greenfield is a village of 412 households that currently relies on a diesel generator running fourteen hours a day. This feasibility study was commissioned by the Greenfield Community Cooperative in March 2024 to assess whether a solar microgrid could replace most of that diesel use."),
        ("Proposed system", "The proposed system combines a 250 kW solar array with 600 kWh of lithium iron phosphate battery storage. The existing diesel generator is kept as a backup. Together the array and the batteries are expected to cover 82 percent of annual electricity demand."),
        ("Costs and financing", "The capital cost is estimated at 410,000 dollars. A regional energy grant covers 40 percent of that amount, and the remainder is financed through a ten-year cooperative loan at 6 percent interest. Annual operation and maintenance is budgeted at 9,500 dollars."),
        ("Expected savings", "Diesel consumption is expected to fall from 180,000 litres to 32,000 litres per year. At current fuel prices the project pays for itself in about seven and a half years."),
        ("Risks", "Heavy monsoon cloud cover between June and August will lower solar output and increase generator use in those months. Battery capacity degrades over time, and a full battery replacement is expected in year twelve. There is a shortage of trained local technicians, and an unresolved land dispute affects the eastern plot proposed for part of the array."),
        ("Recommendation", "The study recommends proceeding in two phases. Phase one installs 150 kW by December 2024. Phase two adds the remaining 100 kW after one year of performance data has been collected. Four local residents should be trained as technicians before phase one is commissioned."),
    ]},
    {"name": HANDBOOK, "title": "Northwind Employee Handbook Excerpt (fictional sample)", "sections": [
        ("Working hours", "The standard working week is 40 hours. Core hours are 10 am to 4 pm. Employees may work remotely up to three days per week with their manager's approval."),
        ("Leave", "Employees receive 24 days of paid annual leave. Up to 8 unused days may be carried over into the next year. Sick leave is 12 days per year, and a medical certificate is required for any absence longer than three consecutive days."),
        ("Parental leave", "The primary caregiver is entitled to 26 weeks of parental leave. The secondary caregiver is entitled to 4 weeks."),
        ("Expenses", "Expense claims must be submitted within 30 days together with receipts. Home internet is reimbursed up to 40 dollars per month. Any travel costing more than 500 dollars needs prior approval from the department head."),
        ("Equipment and security", "Laptops are refreshed every four years. A lost or stolen device must be reported to the IT team within 24 hours. Passwords must be at least 14 characters long and multi-factor authentication is mandatory."),
        ("Performance reviews", "Performance reviews take place twice a year, in April and October. Salary revisions take effect in July."),
        ("Probation and notice", "New hires serve a probation period of six months. The notice period is two weeks during probation and two months after it."),
    ]},
    {"name": FEEDBACK, "title": "Brightcart Customer Feedback Summary, Q3 (fictional sample)", "sections": [
        ("Overview", "Brightcart, a grocery delivery app, collected 2,340 survey responses between July and September. Overall satisfaction was 3.6 out of 5, down from 4.1 in the second quarter."),
        ("Complaints", "Late deliveries were the most common complaint and appeared in 38 percent of negative comments, especially for evening slots. Missing or substituted items appeared in 22 percent. Many customers on older Android phones reported that the app crashes at checkout since the August update."),
        ("Praise", "Customers praised the courteous delivery staff and the quality of fresh produce. The new reorder feature was used by 47 percent of respondents and received the highest rating of any feature, 4.5 out of 5."),
        ("Churn risk", "310 respondents said they are likely to cancel their subscription. The main reason they gave was the increase in the delivery fee from 2 dollars to 3.50 dollars in August."),
        ("Customer suggestions", "The most requested improvements were live order tracking, narrower one-hour delivery windows, and loyalty discounts for long-standing subscribers."),
        ("Recommended actions", "Hire 25 additional evening drivers, ship a hotfix for the checkout crash, review the delivery fee increase, and pilot live tracking in two cities in the fourth quarter."),
    ]},
]

QUESTIONS = [
    {"question": "What share of annual electricity demand is the solar microgrid expected to cover?", "expected_answer": "82 percent of annual demand.", "expected_document": SOLAR},
    {"question": "How will the microgrid's capital cost be paid for?", "expected_answer": "The 410,000 dollar cost is 40 percent covered by a regional energy grant; the rest is a ten-year cooperative loan at 6 percent interest.", "expected_document": SOLAR},
    {"question": "What could reduce solar generation during the rainy season?", "expected_answer": "Heavy monsoon cloud cover between June and August lowers solar output.", "expected_document": SOLAR},
    {"question": "How many unused vacation days can an employee move into the following year?", "expected_answer": "Up to 8 unused days can be carried over.", "expected_document": HANDBOOK},
    {"question": "What should an employee do if their laptop goes missing?", "expected_answer": "Report it to the IT team within 24 hours.", "expected_document": HANDBOOK},
    {"question": "How long is the trial period for a new employee and what notice applies during it?", "expected_answer": "Probation is six months and the notice period during probation is two weeks.", "expected_document": HANDBOOK},
    {"question": "Why are Brightcart customers threatening to leave?", "expected_answer": "Mainly because the delivery fee rose from 2 dollars to 3.50 dollars in August.", "expected_document": FEEDBACK},
    {"question": "What is the most frequent complaint in the customer feedback?", "expected_answer": "Late deliveries, in 38 percent of negative comments, especially evening slots.", "expected_document": FEEDBACK},
    {"question": "Which feature did customers rate best?", "expected_answer": "The reorder feature, rated 4.5 out of 5 and used by 47 percent of respondents.", "expected_document": FEEDBACK},
    {"question": "What is the annual salary of Northwind's chief executive?", "expected_answer": "The documents do not contain this information, so the assistant should say it cannot be answered from the sources.", "expected_document": None},
]


def build(sample: dict) -> bytes:
    buffer = BytesIO()
    name = sample["name"]
    if name.endswith(".pdf"):
        styles = getSampleStyleSheet()
        story = [Paragraph(sample["title"], styles["Title"]), Spacer(1, 12)]
        for number, (heading, text) in enumerate(sample["sections"]):
            if number == 3:
                story.append(PageBreak())
            story += [Paragraph(heading, styles["Heading2"]), Paragraph(text, styles["BodyText"]), Spacer(1, 10)]
        SimpleDocTemplate(buffer, pagesize=A4).build(story)
    elif name.endswith(".docx"):
        doc = Document()
        doc.add_heading(sample["title"], 1)
        for heading, text in sample["sections"]:
            doc.add_heading(heading, 2)
            doc.add_paragraph(text)
        doc.save(buffer)
    else:
        buffer.write((sample["title"] + "\n\n" + "\n\n".join(f"{heading}\n{text}" for heading, text in sample["sections"])).encode("utf-8"))
    return buffer.getvalue()
