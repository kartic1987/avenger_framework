"""Synthetic pharmaceutical R&D papers (PubMed JATS XML, bioRxiv preprint, and internal study) for live demos."""

SAMPLE_PUBMED_XML = """<?xml version="1.0" encoding="utf-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>39841205</PMID>
      <Article>
        <Journal>
          <JournalIssue>
            <PubDate><Year>2026</Year><Month>09</Month><Day>14</Day></PubDate>
          </JournalIssue>
          <Title>Journal of Translational Oncology &amp; Therapeutics</Title>
        </Journal>
        <ArticleTitle>Phase II Evaluation of AVX-412, a Selective KRAS G12C Covalent Inhibitor, in EGFR-Mutant Non-Small Cell Lung Cancer</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND">KRAS G12C and EGFR co-alterations drive acquired resistance in non-small cell lung cancer (NSCLC). Selective covalent inhibition may restore progression-free survival.</AbstractText>
          <AbstractText Label="METHODS">We conducted a multicenter Phase II open-label trial enrolling n = 148 adult patients with advanced NSCLC harboring KRAS G12C mutations. Participants received oral AVX-412 at 240 mg once daily (QD) over 28-day cycles. Cellular potency was confirmed in H358 xenograft assays (IC50 = 14.2 nM).</AbstractText>
          <AbstractText Label="RESULTS">Confirmed objective response rate (ORR) was 46.6% (95% CI: 38.4-55.0%, p = 0.0012), with median progression-free survival (PFS) of 9.4 months. Grade 3 hepatic transaminase elevation occurred in 6.1% of patients and resolved upon dose hold.</AbstractText>
          <AbstractText Label="CONCLUSIONS">AVX-412 demonstrated durable antitumor activity and manageable safety in KRAS G12C NSCLC, supporting Phase III combination evaluation with PD-1 blockade.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>Patel</LastName><ForeName>Neha</ForeName></Author>
          <Author><LastName>Lindqvist</LastName><ForeName>Erik</ForeName></Author>
          <Author><LastName>Deshmukh</LastName><ForeName>Aarav</ForeName></Author>
        </AuthorList>
      </Article>
      <KeywordList>
        <Keyword>KRAS G12C</Keyword>
        <Keyword>AVX-412</Keyword>
        <Keyword>NSCLC</Keyword>
        <Keyword>Phase II Trial</Keyword>
        <Keyword>ORR</Keyword>
      </KeywordList>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="pmid">39841205</ArticleId>
        <ArticleId IdType="doi">10.1093/jtot/2026.39841205</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>39845519</PMID>
      <Article>
        <Journal>
          <JournalIssue>
            <PubDate><Year>2026</Year><Month>10</Month><Day>02</Day></PubDate>
          </JournalIssue>
          <Title>Nature Chemical Biology Advances</Title>
        </Journal>
        <ArticleTitle>Dual GLP-1/GIP Receptor Agonist LY-908 Improves Hepatic Steatosis and Insulin Sensitivity in NASH Models</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND">Metabolic dysfunction-associated steatohepatitis (NASH) lacks well-tolerated dual incretin therapies with sustained antifibrotic activity.</AbstractText>
          <AbstractText Label="METHODS">C57BL/6J mice on amylin liver NASH diet (n = 64) received subcutaneous LY-908 at 30 nmol/kg every 48 hours for 16 weeks alongside human primary hepatocyte organoid co-cultures.</AbstractText>
          <AbstractText Label="RESULTS">LY-908 reduced liver triglyceride content by 54.2% (p &lt; 0.0005) and improved NAFLD Activity Score by 3.1 points versus vehicle, with EC50 = 0.85 nM at GLP-1R and 1.40 nM at GIPR. Mild transient gastrointestinal nausea was noted in 8% of high-dose cohorts.</AbstractText>
          <AbstractText Label="CONCLUSIONS">Potent balanced GLP-1R/GIPR dual agonism achieved rapid metabolic and histological reversal, warranting IND-enabling GLP toxicology studies.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>Chen</LastName><ForeName>Wei-Lin</ForeName></Author>
          <Author><LastName>Rao</LastName><ForeName>Siddharth</ForeName></Author>
        </AuthorList>
      </Article>
      <KeywordList>
        <Keyword>GLP-1R</Keyword>
        <Keyword>GIPR</Keyword>
        <Keyword>LY-908</Keyword>
        <Keyword>NASH</Keyword>
        <Keyword>Organoid</Keyword>
      </KeywordList>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="pmid">39845519</ArticleId>
        <ArticleId IdType="doi">10.1038/ncba.2026.5519</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""

SAMPLE_INTERNAL_AND_PREPRINT_DOCS: list[dict[str, str]] = [
    {
        "filename": "biorxiv_crispr_car_t_preprint.txt",
        "source_type": "bioRxiv Preprint (Synthetic)",
        "license_tier": "CC-BY 4.0 Open Preprint",
        "publication_date": "2026-11-08",
        "authors": "M. Alvarez, K. Subramanian, R. Takahashi",
        "doi_or_id": "bioRxiv:10.1101/2026.11.08.619402",
        "keywords": "CRISPR-Cas9, PD-1, CAR-T, Glioblastoma, Exhaustion, Biomarker",
        "text": """Title: CRISPR-Cas9 Multiplex Knockout of PDCD1 and TOX Prevents CAR-T Exhaustion in Solid Glioblastoma Xenografts

Abstract
Solid tumor microenvironments induce premature CAR-T exhaustion via PD-1 and TOX upregulation. Here we engineered dual PDCD1/TOX knockout anti-EGFRvIII CAR-T cells using ribonucleoprotein CRISPR-Cas9 editing.

Methods
Primary human T cells from healthy donors (n = 18) were electroporated with Cas9 RNP targeting PDCD1 and TOX (editing efficiency 91.4%), expanded for 10 days, and infused intravenously (5 x 10^6 cells) into NSG mice bearing orthotopic U87-EGFRvIII glioblastoma tumors. Serial bioluminescence imaging and single-cell RNA-seq were performed on day 21.

Results
Dual-edited CAR-T cells achieved 78.5% complete tumor regression at day 42 compared to 22.0% with wild-type CAR-T (p = 0.0004, hazard ratio HR = 0.28). Circulating IFN-gamma increased 4.3-fold while tonic exhaustion markers TIM-3 and LAG-3 dropped by 61%. Off-target GUIDE-seq translocation frequency remained below 0.04%.

Conclusion
Dual PDCD1/TOX ablation markedly extends CAR-T persistence without detectable genomic instability, supporting Phase I translational manufacturing readiness.
""",
    },
    {
        "filename": "internal_rd_avx412_pk_formulation.txt",
        "source_type": "Internal R&D Repository",
        "license_tier": "Confidential — Internal Only",
        "publication_date": "2026-11-19",
        "authors": "S. Kulkarni, J. O'Connor (Internal DMPK Team)",
        "doi_or_id": "INT-RPT-2026-089",
        "keywords": "AVX-412, KRAS G12C, Pharmacokinetics, AUC, CYP3A4, Formulation",
        "text": """Title: Internal Pre-Formulation & CYP3A4 DDI Risk Evaluation for AVX-412 Spray-Dried Dispersion Tablets
Sponsor Lead Contact: dr.kulkarni@internal-pharma.example | Study ID: INT-RPT-2026-089

Summary / Abstract
To support Phase III bridging of AVX-412, we evaluated amorphous spray-dried dispersion (SDD) tablet dissolution and CYP3A4 victim drug-drug interaction risk in human hepatocyte microsomes.

Methods
In vitro CYP3A4 phenotyping was executed in pooled human liver microsomes (n = 50 donors) at 0.1 to 10 uM AVX-412 with ketoconazole positive control. Beagle dog crossover pharmacokinetics (n = 12, 240 mg equivalent dose) compared SDD tablet vs reference capsule in fasted/fed states.

Results
SDD tablets increased oral bioavailability (AUC_0-24h = 18,450 ng*h/mL vs 11,200 ng*h/mL for reference capsule, +64.7% exposure, p = 0.003) and eliminated food-effect variability (fed/fasted AUC ratio = 1.08). Fraction metabolized via CYP3A4 was 0.72, indicating moderate sensitivity to strong CYP3A4 inhibitors.

Conclusion
Recommend adopting the SDD tablet for Phase III NSCLC dosing alongside protocol exclusion of concomitant strong CYP3A4 inhibitors such as itraconazole.
""",
    },
]
