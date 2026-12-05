"""Municipal knowledge base policies and synthetic inquiry datasets for testing/simulation."""

DEFAULT_MUNICIPAL_KB = [
    {
        "kb_id": "KB-SOC-101",
        "department": "Social Services",
        "title": "Emergency Food & Utility Assistance Eligibility (SNAP / LIHEAP)",
        "category": "Financial & Food Support",
        "effective_date": "2026-01-15",
        "sla_hours": 24,
        "content": (
            "Households earning at or below 130% of the Federal Poverty Level qualify for expedited municipal SNAP food "
            "benefits within 7 business days and seasonal LIHEAP heating/cooling utility credits up to $850 per year. "
            "Required documents: government photo ID, last 30 days of pay stubs or unemployment notice, and a recent "
            "utility bill. Walk-in intake is available Monday-Friday 8:00 AM-5:00 PM at District Service Centers or online "
            "via the Municipal Benefits Portal. Shut-off notice emergencies trigger same-day crisis triage."
        ),
    },
    {
        "kb_id": "KB-SOC-102",
        "department": "Social Services",
        "title": "Childcare Subsidy & Senior Home Care Enrollment",
        "category": "Family & Senior Care",
        "effective_date": "2026-02-01",
        "sla_hours": 48,
        "content": (
            "Working parents or full-time students with children under age 13 may receive sliding-scale childcare "
            "vouchers covering 60%-95% of licensed provider fees. Adults aged 65+ needing non-medical home care qualify "
            "for up to 15 hours/week through Senior Independence Grants. Complex disability waivers or dual-guardian "
            "custody disputes require verification by a Social Services caseworker."
        ),
    },
    {
        "kb_id": "KB-HSG-201",
        "department": "Housing",
        "title": "Affordable Housing Lottery & Section 8 Waitlist Status",
        "category": "Housing Placement",
        "effective_date": "2026-01-10",
        "sla_hours": 48,
        "content": (
            "The Municipal Affordable Housing Portal opens lottery applications quarterly for households earning 30%-80% "
            "of Area Median Income (AMI). Applicants check waitlist position using their anonymized Confirmation Code "
            "without resubmitting paper forms. Preference tiers apply to local municipal workers, veterans, and "
            "residents displaced by code condemnation. Lease-up inspection occurs within 10 business days of unit match."
        ),
    },
    {
        "kb_id": "KB-HSG-202",
        "department": "Housing",
        "title": "Tenant Eviction Prevention & Emergency Rental Relief",
        "category": "Tenant Protection",
        "effective_date": "2026-03-01",
        "sla_hours": 12,
        "content": (
            "Tenants facing a formal 14-day pay-or-quit or court eviction notice can request Emergency Rental Assistance "
            "(up to 3 months arrears) plus free municipal legal aid mediation. Applications with a scheduled court date "
            "within 10 days are classified High Priority and must be escalated immediately to a Housing Stabilization "
            "specialist with landlord ledger and court docket details."
        ),
    },
    {
        "kb_id": "KB-PRM-301",
        "department": "Permits",
        "title": "Residential Building, Renovation & Solar Permit Processing",
        "category": "Construction & Zoning",
        "effective_date": "2026-02-10",
        "sla_hours": 72,
        "content": (
            "Minor interior renovations under $15,000 not altering structural walls or plumbing stacks qualify for "
            "Express Over-the-Counter Permits approved in 24 hours ($95 base fee). Structural additions, ADUs, and "
            "rooftop solar PV arrays require stamped engineering drawings, zoning setback verification, and take 10-15 "
            "business days for plan review. Inspections can be scheduled 48 hours ahead via PermitTrack."
        ),
    },
    {
        "kb_id": "KB-PRM-302",
        "department": "Permits",
        "title": "Small Business Licensing, Food Truck & Street Event Permits",
        "category": "Business & Events",
        "effective_date": "2026-01-20",
        "sla_hours": 48,
        "content": (
            "New municipal business licenses cost $120 annually and require state tax ID registration plus zoning use "
            "clearance. Mobile food vendors must also pass County Health sanitation inspection and fire suppression checks. "
            "Block parties or street festivals expecting over 250 attendees require Traffic Control Review 21 days prior "
            "and Department Manager sign-off for multi-street closures."
        ),
    },
]

SYNTHETIC_INQUIRY_BENCHMARK = [
    {
        "channel": "Web Portal",
        "inquiry": "What documents do I need for SNAP food assistance and how fast is approval?",
        "is_repeat_contact": False,
    },
    {
        "channel": "Mobile App",
        "inquiry": "I received a 14-day eviction notice and have court next Tuesday—can I get emergency rental relief?",
        "is_repeat_contact": False,
    },
    {
        "channel": "Web Portal",
        "inquiry": "Do I need engineering drawings for an Express permit for minor kitchen cabinets under $10,000?",
        "is_repeat_contact": False,
    },
    {
        "channel": "Voice Transcript",
        "inquiry": "Hi, I already called twice last week about my housing voucher waitlist status, nobody called me back!",
        "is_repeat_contact": True,
    },
    {
        "channel": "Web Portal",
        "inquiry": "How much is a municipal business license and what inspections does a food truck need?",
        "is_repeat_contact": False,
    },
    {
        "channel": "Mobile App",
        "inquiry": "My power shut-off notice is tomorrow morning, my phone is 9876543210 and email is citizen@example.com.",
        "is_repeat_contact": False,
    },
    {
        "channel": "Voice Transcript",
        "inquiry": "We are applying for a disability childcare waiver with shared legal custody and need a formal appeal.",
        "is_repeat_contact": True,
    },
    {
        "channel": "Web Portal",
        "inquiry": "We want to host a street festival for 400 people with two closed blocks and food booths.",
        "is_repeat_contact": False,
    },
]
