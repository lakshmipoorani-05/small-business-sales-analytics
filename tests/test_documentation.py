"""Documentation tests: README and report keep their required structure and honest placeholders."""
import re

from src import config

ROOT = config.PROJECT_ROOT
README_HEADINGS = ["Problem statement", "Objectives", "Key features", "Architecture", "Technology stack", "Dataset",
                   "Project structure", "Installation (Windows PowerShell)", "MongoDB setup", "How to run",
                   "Methodology and measured results", "Data cleaning", "Exploratory findings", "Forecasting",
                   "Customer segmentation", "Excel reporting", "Power BI dashboard", "Business insights", "Testing",
                   "Limitations", "Future improvements", "Author"]
REPORT_SECTIONS = ["Project Title", "Student Details", "Abstract", "Introduction", "Problem Statement", "Objectives",
                   "Existing System and Limitations", "Proposed System", "System Architecture", "Dataset Description",
                   "Methodology", "Data Preprocessing", "MongoDB Database Design", "Exploratory Data Analysis",
                   "Machine Learning Methodology", "Sales Forecasting", "Customer Segmentation", "Power BI Dashboard",
                   "Results", "Business Recommendations", "Testing", "Limitations", "Future Enhancements",
                   "Conclusion", "References"]


def read(path):
    return path.read_text(encoding="utf-8")


def test_readme_has_every_required_section():
    headings = {h.strip() for h in re.findall(r"^#{2,3} (.+)$", read(ROOT / "README.md"), flags=re.M)}
    for needed in README_HEADINGS:
        assert needed in headings, f"README is missing the section '{needed}'"


def test_markdown_links_point_to_existing_files():
    for doc in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), *sorted((ROOT / "powerbi").glob("*.md"))]:
        for target in re.findall(r"\]\(([^)]+)\)", read(doc)):
            if target.startswith(("http", "#", "mailto:")):
                continue
            assert (doc.parent / target.split("#")[0]).exists(), f"{doc.name} links to missing file {target}"


def test_report_has_the_25_numbered_sections_in_order():
    sections = re.findall(r"^## (\d+)\. (.+)$", read(ROOT / "docs" / "project_report.md"), flags=re.M)
    assert [int(n) for n, _ in sections] == list(range(1, 26))
    assert [name.strip() for _, name in sections] == REPORT_SECTIONS


def test_report_contains_honest_ai_declaration_and_placeholders():
    text = read(ROOT / "docs" / "project_report.md")
    assert "## AI/LLM Declaration" in text
    declaration = text.split("## AI/LLM Declaration")[1].split("## Appendix")[0]
    assert "Claude" in declaration and "must review the implementation" in declaration
    assert "[Describe in your own words" in declaration                 # the student's own contribution is left to the student
    for placeholder in ("[Your full name]", "[Register number]", "[licence", "[Insert the five dashboard screenshots"):
        assert placeholder in text, f"missing placeholder {placeholder}"


def test_docs_do_not_claim_a_finished_power_bi_file():
    for path in (ROOT / "README.md", ROOT / "docs" / "project_report.md"):
        text = read(path).lower()
        assert ".pbix" in text and ("built by the user" in text or "built manually" in text or "created manually" in text
                                    or "do not describe it as finished" in text)


def test_all_documents_listed_in_the_project_structure_exist():
    for name in ("data_model.md", "methodology.md", "testing.md", "project_report.md", "github_guide.md", "mongodb_setup.md",
                 "viva_questions.md", "demo_and_submission.md"):
        assert (ROOT / "docs" / name).exists()
    for name in ("dax_measures.md", "dashboard_guide.md", "theme.json"):
        assert (ROOT / "powerbi" / name).exists()


def test_viva_document_has_at_least_30_questions_and_key_sections():
    text = read(ROOT / "docs" / "viva_questions.md")
    assert len(re.findall(r"^### Q\d+\.", text, flags=re.M)) >= 30
    for needed in ("Introductions", "Numbers worth knowing", "30 seconds", "60 seconds", "2 minutes", "Phrases to avoid"):
        assert needed in text
    assert "Did you use AI" in text and "[Say only what is true for you" in text    # honest, student completes it


def test_viva_numbers_match_the_report():
    viva, report = read(ROOT / "docs" / "viva_questions.md"), read(ROOT / "docs" / "project_report.md")
    for figure in ("38,846", "90,876", "0.894", "12,642,501.91", "1,467,457.29", "51,290", "25,035", "1,590"):
        assert figure in viva
    for figure in ("38,846", "90,876", "0.894", "51,290", "25,035", "1,590"):
        assert figure in report


def test_demo_and_submission_guide_has_script_checklist_and_packaging():
    text = read(ROOT / "docs" / "demo_and_submission.md")
    for needed in ("Demo script", "Final checklist before submission", "Packaging the submission ZIP",
                   "Compress-Archive", "--skip-mongodb", "Do not claim work you did not do"):
        assert needed in text, needed
