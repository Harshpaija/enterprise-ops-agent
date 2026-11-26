import os
from fpdf import FPDF

DOCS_DIR = os.path.join(os.path.dirname(__file__), "raw_docs")

VENDOR_SPECS = [
    {
        "filename": "apex_logistics_sla.pdf",
        "vendor_name": "Apex Logistics",
        "tier": "Gold",
        "email": "contact@apexlogistics.com",
        "promised_days": 3,
        "grace_period_days": 1,
        "penalty_pct": 5.0,
        "quarterly_cap": 15000.0,
        "summary": "Premier priority freight and logistics provider specializing in mission-critical hardware distribution."
    },
    {
        "filename": "swiftfreight_sla.pdf",
        "vendor_name": "SwiftFreight",
        "tier": "Gold",
        "email": "ops@swiftfreight.com",
        "promised_days": 2,
        "grace_period_days": 0,
        "penalty_pct": 7.5,
        "quarterly_cap": 20000.0,
        "summary": "Expedited transit partner operating continuous zero-delay priority corridors."
    },
    {
        "filename": "novasupply_sla.pdf",
        "vendor_name": "NovaSupply",
        "tier": "Silver",
        "email": "support@novasupply.io",
        "promised_days": 5,
        "grace_period_days": 2,
        "penalty_pct": 3.0,
        "quarterly_cap": 8000.0,
        "summary": "Regional consolidation carrier handling high-density industrial cargo shipments."
    },
    {
        "filename": "zenith_cargo_sla.pdf",
        "vendor_name": "Zenith Cargo",
        "tier": "Silver",
        "email": "dispatch@zenithcargo.com",
        "promised_days": 4,
        "grace_period_days": 1,
        "penalty_pct": 4.0,
        "quarterly_cap": 10000.0,
        "summary": "Specialized logistics and sensor transportation provider with dedicated transit hubs."
    },
    {
        "filename": "metrohaul_sla.pdf",
        "vendor_name": "MetroHaul",
        "tier": "Standard",
        "email": "service@metrohaul.com",
        "promised_days": 5,
        "grace_period_days": 2,
        "penalty_pct": 2.5,
        "quarterly_cap": 5000.0,
        "summary": "Standard regional distribution and overland ground freight carrier."
    }
]


class ContractPDF(FPDF):
    def __init__(self, vendor_name: str):
        super().__init__()
        self.vendor_name = vendor_name

    def header(self):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, f"MASTER SERVICES AGREEMENT & SLA - {self.vendor_name.upper()}", border=0, ln=1, align="R")
        self.line(10, 18, 200, 18)
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(140, 140, 140)
        self.cell(0, 10, f"Page {self.page_no()} | Confidential & Proprietary - Enterprise Operations", align="C")


def create_vendor_pdf(spec: dict, output_path: str):
    pdf = ContractPDF(spec["vendor_name"])
    pdf.set_auto_page_break(auto=True, margin=15)
    
    # Page 1: Agreement Overview & Operational Scope
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(24, 43, 73)
    pdf.cell(0, 12, "MASTER SERVICE AGREEMENT & SLA POLICY", ln=1, align="L")
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(70, 70, 70)
    pdf.cell(0, 8, f"Carrier Partner: {spec['vendor_name']} | Classification: Tier {spec['tier']}", ln=1, align="L")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(16, 37, 66)
    pdf.cell(0, 8, "Section 1. Purpose and Operational Scope", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 40)
    scope_text = (
        f"This Master Service Agreement ('Agreement') governs operational logistics, transport delivery "
        f"timelines, and service level commitments between the Enterprise Shipper and {spec['vendor_name']} "
        f"('{spec['vendor_name']}', contact: {spec['email']}). "
        f"{spec['summary']} Under this Agreement, {spec['vendor_name']} is categorized as a Tier {spec['tier']} carrier "
        f"and is granted primary fulfillment rights across contracted domestic and cross-regional supply routes. "
        f"All orders dispatched through {spec['vendor_name']} are subject to strict punctuality metrics, real-time "
        f"telemetry logging, and adherence to the delivery timelines detailed herein."
    )
    pdf.multi_cell(0, 6, scope_text)
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(16, 37, 66)
    pdf.cell(0, 8, "Section 2. Standard Service Level Commitments & Transit Times", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 40)
    sla_text = (
        f"2.1 Standard Transit SLA: {spec['vendor_name']} agrees to execute final delivery for all standard and "
        f"expedited shipments within a maximum of {spec['promised_days']} calendar days from pickup receipt confirmation.\n"
        f"2.2 Transit Measurement: The transit window commences immediately upon initial carrier depot scan and concludes "
        f"strictly upon recorded recipient destination receipt (actual_days).\n"
        f"2.3 Permissible Grace Period: A mandatory contractual grace period of {spec['grace_period_days']} calendar day(s) "
        f"shall apply to late shipments prior to the accrual of liquidated damages. Delivery delays falling within or equal to "
        f"{spec['grace_period_days']} day(s) beyond promised_days shall not incur direct financial penalty assessments."
    )
    pdf.multi_cell(0, 6, sla_text)
    pdf.ln(6)

    # Page 2: Liquidated Damages, Penalties, and Financial Caps
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(16, 37, 66)
    pdf.cell(0, 8, "Section 3. Liquidated Damages & Delay Penalty Schedule", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 40)
    
    if spec['grace_period_days'] == 0:
        condition_str = f"any delay where delay_days >= 1 calendar day"
    else:
        condition_str = f"any delayed shipment where delay_days exceeds {spec['grace_period_days']} calendar day(s)"

    penalty_text = (
        f"3.1 Financial Penalty Assessment: For {condition_str}, {spec['vendor_name']} shall be assessed liquidated "
        f"damages equal to exactly {spec['penalty_pct']:.1f}% of the total order revenue (total_revenue) for each affected order.\n"
        f"3.2 Mathematical Formula: Liquidated damages per eligible delayed order are computed as:\n"
        f"    Penalty Amount = Total Order Revenue * ({spec['penalty_pct']:.1f} / 100)\n"
        f"3.3 Assessment Invoicing: Calculated penalty amounts shall be aggregated at the conclusion of each operating quarter "
        f"(Q1, Q2, Q3, Q4) and credited back against the enterprise monthly freight disbursement billing."
    )
    pdf.multi_cell(0, 6, penalty_text)
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(16, 37, 66)
    pdf.cell(0, 8, "Section 4. Quarterly Financial Liability Cap", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 40)
    cap_text = (
        f"4.1 Cumulative Ceiling: Notwithstanding anything to the contrary in this Agreement, the aggregate liquidated damages "
        f"assessed against {spec['vendor_name']} shall not exceed a strict quarterly cap of ${spec['quarterly_cap']:,.2f} "
        f"(the 'Quarterly Cap') within any single fiscal quarter (Q1, Q2, Q3, or Q4).\n"
        f"4.2 Cap Application: If the cumulative un-capped penalty sum for a quarter exceeds ${spec['quarterly_cap']:,.2f}, "
        f"the total recoverable penalty shall be capped at precisely ${spec['quarterly_cap']:,.2f}.\n"
        f"4.3 Non-Roll-Forward: Unused liability headroom does not roll forward between quarters."
    )
    pdf.multi_cell(0, 6, cap_text)
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(16, 37, 66)
    pdf.cell(0, 8, "Section 5. Claims Filing & Dispute Protocol", ln=1)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(40, 40, 40)
    claims_text = (
        f"5.1 Automated Audit: The enterprise operations system runs automated quarterly audits matching order revenues, "
        f"telemetry delivery logs (actual_days), and promised SLAs ({spec['promised_days']} days).\n"
        f"5.2 Written Notice: Formal dispute notifications shall be directed to {spec['email']} within 45 days after the end of each quarter.\n"
        f"5.3 Arbitration: Unresolved claim variances exceeding $25,000 shall be submitted to binding expedited commercial arbitration."
    )
    pdf.multi_cell(0, 6, claims_text)

    pdf.output(output_path)


def generate_all_documents():
    os.makedirs(DOCS_DIR, exist_ok=True)
    generated_files = []
    for spec in VENDOR_SPECS:
        path = os.path.join(DOCS_DIR, spec["filename"])
        create_vendor_pdf(spec, path)
        generated_files.append(path)
        print(f"Generated: {path}")
    return generated_files


if __name__ == "__main__":
    generate_all_documents()
