"""
Upload raw PDFs from raw_pdfs/ to MinIO, then generate and upload 8 synthetic
legal FAQ documents so the full knowledge base is ready for ingestion.

Run from the project root:
    python scripts/document_seeder.py
"""

import os
import sys
from pathlib import Path

import boto3
import structlog
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()

log = structlog.get_logger()

# ---------------------------------------------------------------------------
# MinIO config from environment
# ---------------------------------------------------------------------------

MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9100")
# When running outside Docker, the mapped port is 9100
_endpoint = MINIO_ENDPOINT
if _endpoint in ("minio:9000",):
    _endpoint = "localhost:9100"

MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "albanian-legal")

# ---------------------------------------------------------------------------
# Synthetic documents — "Article X —" format so chunk_by_article() works
# ---------------------------------------------------------------------------

SYNTHETIC_DOCS = [
    {
        "filename": "faq_labor_rights.txt",
        "law_name": "Albanian Labor Law FAQ",
        "content": """\
FREQUENTLY ASKED QUESTIONS — EMPLOYEE RIGHTS IN ALBANIA

Article 1 — What is the minimum wage in Albania?
The minimum wage in Albania is set by Decision of the Council of Ministers. \
As of recent amendments, the gross minimum wage applies to all employees \
working under a full-time contract. Employers who pay below this threshold \
face administrative fines under Article 170 of the Labor Code.

Article 2 — How many days of annual leave is an employee entitled to?
Under Article 89 of the Labor Code, employees are entitled to a minimum of \
20 working days of paid annual leave per calendar year. Employees in \
hazardous occupations receive additional leave as specified by collective \
agreements or Council of Ministers decisions.

Article 3 — What are the grounds for employment termination by the employer?
Under Article 143 of the Labor Code, an employer may terminate a contract \
for: (a) objective economic reasons such as restructuring; (b) employee \
incapacity due to health; (c) professional inadequacy proven by evaluation; \
(d) disciplinary reasons following repeated warnings. Termination without \
just cause entitles the employee to compensation equal to one month's wage \
for each year of service.

Article 4 — Is an employer allowed to terminate a pregnant employee?
Article 149 of the Labor Code prohibits termination of a pregnant employee \
or an employee on maternity leave. Any such termination is null and void. \
The employee may seek reinstatement and compensation through the courts.

Article 5 — What notice period is required before termination?
Article 144 requires a minimum notice period of: 2 weeks for employees with \
less than 6 months service; 1 month for 6 months to 2 years; 2 months for \
2 to 5 years; 3 months for more than 5 years of continuous service.

Article 6 — Can employees form or join a trade union?
Article 174 of the Labor Code guarantees every employee the right to form \
and join trade unions freely. Discrimination against union members is \
prohibited. Employers may not condition employment on union membership or \
non-membership.

Article 7 — What are the maximum working hours per week?
Article 76 sets the standard working week at 40 hours. Overtime is capped \
at 200 hours per year. Overtime compensation must be at least 125% of the \
normal hourly rate, rising to 150% on public holidays.

Article 8 — What is maternity leave entitlement?
Article 104 provides 365 days of maternity leave, of which at least 35 days \
must be taken before the expected birth date. Social insurance covers wage \
replacement during this period at a rate set by the social insurance law.

Article 9 — Are employment contracts required to be in writing?
Article 22 requires every employment contract to be concluded in writing \
before the employee begins work. The contract must specify: job title, \
duties, remuneration, working hours, and duration if fixed-term.

Article 10 — What remedies exist for unfair dismissal?
Under Article 145, an employee who considers dismissal unjustified may \
appeal to the competent court within 180 days. The court may order \
reinstatement, payment of back wages, and additional compensation up to \
12 months' salary depending on length of service.
""",
    },
    {
        "filename": "faq_copyright.txt",
        "law_name": "Albanian Copyright Law FAQ",
        "content": """\
FREQUENTLY ASKED QUESTIONS — COPYRIGHT IN ALBANIA

Article 1 — What works are protected by Albanian copyright law?
Under Law No. 35/2016 on Copyright and Related Rights, protection covers: \
(a) literary, scientific, and artistic works expressed in any form; \
(b) computer programs; (c) databases; (d) derivative works such as \
translations, adaptations, and anthologies, provided they are original.

Article 2 — How long does copyright protection last?
Article 30 provides that protection lasts for the lifetime of the author \
plus 70 years after death. For works of joint authorship, the 70-year \
period begins after the death of the last surviving author. Works created \
by legal persons are protected for 70 years from publication.

Article 3 — Does copyright require registration?
Albanian copyright arises automatically upon creation and fixation of the \
work. Registration with the Copyright Office provides evidentiary benefits \
but is not a condition for protection under Article 10 of the Law.

Article 4 — What are the author's moral rights?
Article 16 establishes inalienable moral rights: (a) right of disclosure — \
the author decides when and how to publish; (b) right of attribution — \
the author's name must appear on all copies; (c) right of integrity — \
protection against modifications that harm the author's reputation.

Article 5 — What constitutes copyright infringement?
Infringement occurs when a work is reproduced, distributed, communicated \
to the public, or made available online without the rights holder's \
authorisation. Article 76 lists exceptions including private copying \
and quotation for informational purposes.

Article 6 — What are the penalties for copyright infringement?
Criminal penalties under Article 148 of the Criminal Code include fines \
and imprisonment of up to 3 years for commercial-scale infringement. \
Civil remedies include damages, injunction, and seizure of infringing copies.

Article 7 — What are related rights?
Chapter IV protects performers, phonogram producers, and broadcasting \
organisations. Performers' rights last 50 years from the performance; \
phonogram producers' rights last 70 years from publication.

Article 8 — Can copyright be transferred?
Economic rights may be assigned or licensed by written contract under \
Article 50. Moral rights are personal and cannot be transferred or waived. \
Exclusive licences must be registered to be enforceable against third parties.
""",
    },
    {
        "filename": "faq_company_registration.txt",
        "law_name": "Albanian Business Registration FAQ",
        "content": """\
FREQUENTLY ASKED QUESTIONS — STARTING A BUSINESS IN ALBANIA

Article 1 — What business forms are available in Albania?
Law No. 9901/2008 on Entrepreneurs and Companies provides for: \
(a) Sole proprietorship (Tregtari Individual); \
(b) General partnership (Shoqëri Kolektive); \
(c) Limited partnership (Shoqëri Komandite); \
(d) Limited liability company or LLC (Shoqëri me Përgjegjësi të Kufizuar — SHPK); \
(e) Joint-stock company (Shoqëri Aksionare — SHA).

Article 2 — What is the minimum capital for an LLC?
Article 81 of Law 9901/2008 sets the minimum share capital for an SHPK at \
100 ALL (Albanian Lek), making it accessible for small businesses. The \
capital must be fully subscribed at incorporation.

Article 3 — How do I register a company?
Registration is handled by the National Business Centre (QKB) under Law \
No. 9723/2007. Required documents: (a) application form; (b) identity \
documents of founders; (c) memorandum and articles of association; \
(d) proof of registered address. Registration is completed within one \
business day online at e-albania.al.

Article 4 — What taxes apply to businesses?
Corporate income tax is levied at 15% on net profit under Law No. 8438/1998. \
VAT at 20% applies to businesses with annual turnover above 10 million ALL. \
Simplified profit tax at 7.5% applies to small businesses below this threshold.

Article 5 — What are the annual reporting obligations?
All companies must file annual financial statements with the National \
Registration Centre within 30 days of the annual general meeting. Listed \
companies must comply with additional IFRS reporting requirements.

Article 6 — Can foreigners own 100% of an Albanian company?
Law No. 7764/1993 on Foreign Investment guarantees equal treatment for \
foreign investors. There is no restriction on 100% foreign ownership except \
in certain strategic sectors requiring special permits.
""",
    },
    {
        "filename": "faq_data_protection.txt",
        "law_name": "Albanian Data Protection FAQ",
        "content": """\
FREQUENTLY ASKED QUESTIONS — DATA PROTECTION IN ALBANIA

Article 1 — What law governs data protection in Albania?
Law No. 9887/2008 on Personal Data Protection, as amended, and the newer \
Law No. 124/2024 align Albanian data protection with the EU GDPR framework. \
The supervisory authority is the Information and Data Protection Commissioner (IDP).

Article 2 — What is personal data under Albanian law?
Article 3 defines personal data as any information relating to an identified \
or identifiable natural person. Special categories include health data, \
biometric data, political opinions, religious beliefs, and racial or ethnic origin.

Article 3 — What are the legal bases for processing personal data?
Article 7 recognises six lawful bases: (a) consent of the data subject; \
(b) performance of a contract; (c) compliance with a legal obligation; \
(d) protection of vital interests; (e) performance of a public task; \
(f) legitimate interests of the controller, balanced against data subject rights.

Article 4 — What are the rights of data subjects?
Data subjects have: right of access (Article 12); right to rectification \
(Article 13); right to erasure (Article 14); right to restriction of \
processing (Article 15); right to data portability (Article 16); \
right to object to processing (Article 17).

Article 5 — What are the obligations of data controllers?
Controllers must: implement privacy by design and by default; maintain a \
Record of Processing Activities; appoint a Data Protection Officer where \
required; report personal data breaches to the IDP within 72 hours; \
conduct Data Protection Impact Assessments for high-risk processing.

Article 6 — What are the penalties for violations?
The IDP may impose administrative fines up to 3% of annual turnover or \
1,000,000 ALL, whichever is higher, for violations of the law. Criminal \
sanctions apply to intentional unlawful disclosure of special category data.

Article 7 — Are data transfers outside Albania permitted?
Cross-border transfers to countries with adequate protection are permitted. \
Transfers to other countries require appropriate safeguards such as standard \
contractual clauses approved by the IDP or binding corporate rules.
""",
    },
    {
        "filename": "summary_civil_vs_criminal.txt",
        "law_name": "Albanian Civil vs Criminal Liability",
        "content": """\
LEGAL SUMMARY — CIVIL AND CRIMINAL LIABILITY IN ALBANIA

Article 1 — Overview of civil liability
Civil liability under the Albanian Civil Code (Law No. 7850/1994) obligates \
a person who causes damage to another to make full reparation. Article 608 \
establishes the general tort rule: any person who through unlawful and culpable \
conduct causes damage to another is obligated to compensate that damage.

Article 2 — Elements of civil liability
Four elements must be proven: (a) an unlawful act or omission; \
(b) fault (intent or negligence); (c) damage suffered; \
(d) a causal link between the act and the damage. Article 620 provides \
strict liability for damage caused by hazardous activities.

Article 3 — Statute of limitations for civil claims
Article 115 of the Civil Code provides a general limitation period of 3 years \
from when the claimant knew or ought to have known of the damage and the \
identity of the liable person. Claims for physical integrity have a 10-year \
limitation period.

Article 4 — Overview of criminal liability
Criminal liability under the Albanian Criminal Code (Law No. 7895/1995) \
attaches to natural persons who commit criminal offences with intent or, \
where expressly provided, through negligence. Legal persons may also be \
criminally liable under Article 45/a for offences committed in their interest.

Article 5 — Key differences between civil and criminal liability
Civil liability focuses on compensation of the victim; criminal liability \
focuses on punishment and deterrence. The burden of proof in criminal \
proceedings is "beyond reasonable doubt"; in civil proceedings it is the \
"balance of probabilities." The same act may give rise to both civil and \
criminal proceedings simultaneously.

Article 6 — Concurrent liability
A victim may bring a civil claim for damages within criminal proceedings \
(partie civile) under Article 58 of the Criminal Procedure Code, or \
separately before a civil court after the criminal judgment. A criminal \
conviction creates a rebuttable presumption of civil liability.
""",
    },
    {
        "filename": "summary_court_hierarchy.txt",
        "law_name": "Albanian Court System Summary",
        "content": """\
LEGAL SUMMARY — ALBANIAN COURT HIERARCHY

Article 1 — Constitutional Court
The Constitutional Court (Gjykata Kushtetuese) is the supreme interpreter \
of the Constitution under Articles 124–134 of the Constitution of Albania. \
It has jurisdiction over: constitutionality of laws; compatibility of \
international agreements; protection of fundamental rights. Its decisions \
are final and binding on all courts and state institutions.

Article 2 — Supreme Court
The Supreme Court (Gjykata e Lartë) is the highest court of general \
jurisdiction under Article 136 of the Constitution. It hears appeals on \
points of law from all Courts of Appeal and ensures uniform application \
of the law throughout Albania.

Article 3 — Courts of Appeal
Five Courts of Appeal (Gjykata e Apelit) sit in Tirana, Durrës, Shkodër, \
Gjirokastër, and Korçë. They hear appeals against first-instance judgments \
in civil, criminal, and administrative matters.

Article 4 — Courts of First Instance
District courts (Gjykata e Rrethit Gjyqësor) across all judicial districts \
are the entry point for most civil and criminal cases. Specialised courts \
include the Court against Corruption and Organised Crime (GJKKO).

Article 5 — Administrative Courts
The Administrative Court of Appeal and first-instance Administrative Courts \
were established under Law No. 49/2012 to handle disputes between citizens \
and public administration, including appeals against administrative decisions.

Article 6 — Special Anti-Corruption Courts
The Special Anti-Corruption Prosecutor's Office (SPAK) and GJKKO were \
established by constitutional amendments in 2016 (Justice Reform) to \
investigate and prosecute high-level corruption and organised crime with \
full independence from political influence.
""",
    },
    {
        "filename": "case_study_trademark.txt",
        "law_name": "Albanian Trademark Dispute Case Study",
        "content": """\
CASE STUDY — TRADEMARK DISPUTE RESOLUTION IN ALBANIA

Article 1 — Applicable law
Trademark disputes in Albania are governed by Law No. 9947/2008 on \
Industrial Property, as amended. The General Directorate of Industrial \
Property (GDIP) administers trademark registration and handles \
administrative opposition proceedings.

Article 2 — Trademark registration requirements
Article 98 requires that a trademark be distinctive, not descriptive of \
goods or services, and not identical or confusingly similar to earlier marks. \
An application must include: (a) applicant details; (b) representation of \
the mark; (c) list of goods/services by Nice Classification class.

Article 3 — Opposition proceedings
Within 3 months of publication of the trademark application in the Official \
Gazette, any interested party with an earlier right may file an opposition \
with the GDIP under Article 115. Grounds include likelihood of confusion \
with an earlier registered mark, bad faith, and violation of prior rights.

Article 4 — Administrative appeal
A decision of the GDIP may be appealed to the Appeals Commission within \
the GDIP within 30 days. The Appeals Commission must decide within 3 months. \
Its decision may be further appealed to the Tirana District Court.

Article 5 — Court proceedings
Courts adjudicate trademark infringement claims under Article 141, which \
grants rights holders the ability to seek injunctions, damages calculated \
on lost profits or a reasonable royalty, and destruction of infringing goods. \
Urgent interim measures may be obtained ex parte where delay would cause \
irreparable harm.

Article 6 — Criminal sanctions
Article 147 of the Criminal Code provides penalties of a fine or up to 3 years \
imprisonment for commercial-scale trademark counterfeiting. Border measures \
allow customs authorities to detain suspected counterfeit goods.
""",
    },
    {
        "filename": "case_study_termination.txt",
        "law_name": "Albanian Employment Termination Case Study",
        "content": """\
CASE STUDY — EMPLOYMENT TERMINATION: LAWFUL vs UNLAWFUL

Article 1 — Legal framework
Employment termination in Albania is governed by Chapter X of the Labor Code \
(Law No. 7961/1995, as amended). Both employer and employee may terminate, \
subject to conditions and notice requirements. Courts review dismissals for \
compliance with substantive and procedural requirements.

Article 2 — Lawful termination by employer — objective reasons
Under Article 143(1)(a), an employer may terminate for genuine economic, \
technological, or organisational reasons. Requirements: (a) the reason must \
be real and documented; (b) the employer must first attempt reassignment; \
(c) written notice of the specific reason must be given; \
(d) the applicable notice period must be respected.

Article 3 — Lawful termination for disciplinary reasons
Article 143(1)(d) permits dismissal for serious disciplinary breach or \
repeated minor breaches after prior written warning. Procedure: the \
employee must be heard before a decision is made; the decision must be \
in writing stating the grounds; the employee has 5 days to respond.

Article 4 — Unlawful termination — prohibited grounds
Article 144/a prohibits termination on grounds of: pregnancy or maternity \
leave; union membership or activity; race, gender, religion, or political \
opinion; filing a complaint against the employer. Such terminations are \
automatically null and void.

Article 5 — Remedies for unlawful termination
Article 145 provides three remedies: (a) reinstatement to the same position; \
(b) payment of wages from dismissal to reinstatement; \
(c) in lieu of reinstatement: compensation of 12 months' wages plus \
severance calculated at 1 month per year of service up to 12 months.

Article 6 — Procedural requirements — notice periods
Notice periods under Article 144: less than 6 months service = 2 weeks; \
6 months to 2 years = 1 month; 2 to 5 years = 2 months; \
over 5 years = 3 months. Payment in lieu of notice is permitted. \
Failure to give proper notice converts the termination into wrongful dismissal.
""",
    },
]


def get_client() -> boto3.client:
    return boto3.client(
        "s3",
        endpoint_url=f"http://{_endpoint}",
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
    )


def upload_pdf(client, path: Path) -> None:
    key = f"raw/{path.name}"
    try:
        client.head_object(Bucket=MINIO_BUCKET, Key=key)
        log.info("already_exists", key=key)
    except ClientError:
        client.upload_file(str(path), MINIO_BUCKET, key)
        log.info("uploaded_pdf", key=key)


def upload_synthetic(client, doc: dict) -> None:
    key = f"raw/{doc['filename']}"
    data = doc["content"].encode("utf-8")
    try:
        client.head_object(Bucket=MINIO_BUCKET, Key=key)
        log.info("already_exists", key=key)
    except ClientError:
        client.put_object(
            Bucket=MINIO_BUCKET,
            Key=key,
            Body=data,
            ContentLength=len(data),
            ContentType="text/plain; charset=utf-8",
        )
        log.info("uploaded_synthetic", key=key)


def main() -> None:
    client = get_client()

    # Step 1 — upload real PDFs
    raw_dir = Path(__file__).parent.parent / "raw_pdfs"
    pdfs = sorted(raw_dir.glob("*.pdf"))
    if not pdfs:
        log.warning("no_pdfs_found", directory=str(raw_dir))
    else:
        log.info("uploading_pdfs", count=len(pdfs))
        for pdf in pdfs:
            upload_pdf(client, pdf)

    # Step 2 — generate and upload synthetic docs
    log.info("uploading_synthetic_docs", count=len(SYNTHETIC_DOCS))
    for doc in SYNTHETIC_DOCS:
        upload_synthetic(client, doc)

    # Summary
    paginator = client.get_paginator("list_objects_v2")
    all_keys = []
    for page in paginator.paginate(Bucket=MINIO_BUCKET, Prefix="raw/"):
        for obj in page.get("Contents", []):
            all_keys.append(obj["Key"])

    log.info("seed_complete", total_objects=len(all_keys))
    print(f"\nMinIO bucket '{MINIO_BUCKET}' now contains {len(all_keys)} objects under raw/")
    for k in sorted(all_keys):
        print(f"  {k}")


if __name__ == "__main__":
    main()
