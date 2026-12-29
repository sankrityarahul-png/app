"""SQLite PYQ Archive & Topic Indexer for JEE, AP EAMCET, TS EAMCET, and NEET."""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader

WEBAPP_DIR = Path(__file__).resolve().parent
ROOT_DIR = WEBAPP_DIR.parent
DATA_DIR = WEBAPP_DIR / "data"
if os.environ.get("VERCEL") != "1":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "pyq_bank.db"

EXAM_FOLDERS = {
    "JEE": ROOT_DIR / "Jee",
    "AP EAMCET": ROOT_DIR / "Ap eamcet",
    "TS EAMCET": ROOT_DIR / "ts eamcet",
    "NEET": ROOT_DIR / "Neet",
    "NEET_FULL": ROOT_DIR / "Neet'",
}

_DB_LOCK = threading.RLock()

# Curated JEE / EAMCET / NEET syllabus topics -> keyword weights (case-insensitive regexes).
TOPIC_RULES: dict[str, list[tuple[str, list[str]]]] = {
    "Physics": [
        ("Units & Measurements", [r"dimension", r"least count", r"significant figure", r"percentage error", r"screw gauge", r"vernier", r"minimum division", r"fundamental unit", r"unit of length|new unit", r"error in", r"measuring"]),
        ("Kinematics", [r"\bprojectile\b", r"\bvelocity\b", r"\bacceleration\b", r"displacement", r"free fall", r"vertical(?:ly)?\s+(?:up|down)", r"trajectory", r"relative velocity", r"retards|retardation", r"horizontal range", r"time of flight", r"projected with", r"distances? traversed", r"initial speed", r"uniformly accelerated", r"circular path"]),
        ("Laws of Motion & Friction", [r"\bfriction\b", r"\bpulley\b", r"\btension\b", r"newton", r"inclined plane", r"block of mass", r"banking of road", r"centripetal", r"centrifugal", r"coefficient of friction", r"blocks?\b.*string"]),
        ("Work, Energy & Power", [r"kinetic energy", r"potential energy", r"\bwork done\b", r"\bpower\b", r"spring constant", r"\bcollision\b", r"coefficient of restitution", r"conservative force", r"elastic collision", r"inelastic", r"conservation of energy"]),
        ("Rotational Motion", [r"moment of inertia", r"angular momentum", r"angular velocity", r"\btorque\b", r"rolling", r"radius of gyration", r"centre of mass|center of mass", r"flywheel", r"solid sphere|hollow sphere|circular disc|uniform rod", r"angular acceleration"]),
        ("Gravitation", [r"gravitation", r"escape velocity", r"orbital", r"\bsatellite\b", r"kepler", r"acceleration due to gravity", r"planet|earth.*radius|height above"]),
        ("Properties of Matter & Fluids", [r"young'?s modulus", r"bulk modulus", r"viscosity", r"surface tension", r"bernoulli", r"capillary", r"reynolds", r"poiseuille", r"terminal velocity", r"streamline", r"elastic", r"cross.?section", r"liquid.*density|density.*liquid", r"soap bubble", r"liquid drop", r"buoyant|archimedes", r"shear|stress|strain", r"pressure.*tube|fluid"]),
        ("Thermodynamics & KTG", [r"thermodynamic", r"\badiabatic\b", r"\bisothermal\b", r"\bcarnot\b", r"\bentropy\b", r"ideal gas", r"rms speed", r"degrees of freedom", r"specific heat", r"stefan", r"black body", r"thermal conductivity", r"heat engine", r"diatomic|monoatomic|polyatomic", r"piston|cylinder", r"isobaric|isochoric", r"mean free path", r"boyle|charles", r"heat.*supplied|internal energy"]),
        ("Oscillations & Waves", [r"\bpendulum\b", r"\bshm\b", r"simple harmonic", r"\bbeats\b", r"doppler", r"standing wave", r"sound wave", r"organ pipe", r"wavelength", r"phase difference", r"superpos", r"amplitude", r"frequency of oscillation", r"spring is cut", r"time period", r"harmonic", r"resonanc.*pipe|tuning fork", r"string.*vibrat", r"intensity.*wave"]),
        ("Electrostatics & Capacitance", [r"\bcapacitor\b", r"\bcapacitance\b", r"\bdielectric\b", r"electric field", r"electric flux", r"gauss'?s law", r"coulomb", r"electric dipole", r"equipotential", r"electrostatic", r"point charges?", r"charge.*placed", r"electric potential", r"charged.*shell|conducting sphere"]),
        ("Current Electricity", [r"\bresist", r"\bwheatstone\b", r"\bpotentiometer\b", r"\bgalvanometer\b", r"kirchhoff", r"ohm'?s law", r"meter bridge", r"drift velocity", r"current density", r"\bemf\b", r"internal resistance", r"ammeter|voltmeter", r"electric current", r"battery.*circuit", r"steady state.*current"]),
        ("Magnetism & EMI", [r"magnetic field", r"\bsolenoid\b", r"\bcyclotron\b", r"lorentz", r"faraday", r"\blenz\b", r"\binductance\b", r"\binductor\b", r"\btransformer\b", r"biot.?savart", r"alternating current|\bac circuit\b", r"\blcr\b", r"reactance", r"impedance", r"magnetic dipole", r"electromagnetic", r"bar magnet|ferromagnet|diamagnet|paramagnet", r"self.?induct|mutual.?induct", r"toroid", r"magnetic flux", r"eddy current", r"coil.*turns"]),
        ("Ray & Wave Optics", [r"refractive index", r"\bprism\b", r"\blens\b", r"focal length", r"concave mirror|convex mirror|plane mirror", r"\bdiffraction\b", r"\binterference\b", r"young'?s double", r"polariz", r"snell", r"magnification", r"total internal", r"light ray", r"incident.*emerg", r"optical", r"brewster", r"slit", r"fringe width", r"critical angle", r"microscope|telescope"]),
        ("Modern Physics & Semiconductors", [r"photoelectric", r"\bphoton\b", r"de.?broglie", r"\bbohr\b", r"half.?life", r"radioactiv", r"binding energy", r"nuclear", r"isotope", r"\bdiode\b", r"\bzener\b", r"transistor", r"logic gate", r"semiconductor", r"\bp-n\b|p-type|n-type", r"work function", r"x-ray", r"mass defect", r"fission|fusion", r"alpha particle|beta particle", r"threshold frequency", r"inputs.*output|truth table|nand|nor|xor", r"hydrogen atom|spectral line", r"rectifier"]),
    ],
    "Chemistry": [
        ("Atomic Structure", [r"ionization energy", r"quantum number", r"orbital", r"heisenberg", r"rydberg", r"balmer|lyman|paschen", r"bohr radius", r"electronic configuration", r"\bnode[s]?\b", r"radiation.*wavelength|wavelength.*å", r"de.?broglie", r"planck", r"isobar|isotone", r"magnetic quantum|azimuthal"]),
        ("Chemical Bonding & Periodic", [r"hybridiz", r"dipole moment", r"bond order", r"bond angle", r"bond enthalpy", r"electronegativ", r"\bvsepr\b", r"molecular orbital", r"ionization enthalpy", r"atomic radi", r"hydrogen bond", r"isoelectronic", r"covalent radi|bond length", r"square planar|tetrahedral|octahedral|trigonal|pyramidal|bent|see.?saw|linear.*shape|geometry of", r"electron gain|periodic table|ionic radi", r"diamagnetic|paramagnetic.*molecule", r"fajan|lattice energy"]),
        ("Mole Concept & Solutions", [r"molarity", r"molality", r"mole fraction", r"boiling point", r"freezing point", r"osmotic pressure", r"raoult", r"empirical formula", r"limiting reagent", r"stoichiom", r"vapour pressure", r"elevation|depression", r"at stp", r"molar mass", r"number of atoms|number of molecules|avogadro", r"semi.?permeable|osmosis", r"henry'?s law", r"van'?t hoff", r"purity|weight percent|mass percentage", r"normality|ppm\b"]),
        ("Thermodynamics & Equilibrium", [r"enthalpy", r"gibbs", r"entropy", r"\bkp\b|\bkc\b", r"equilibrium constant", r"le chatelier", r"\bph\b", r"\bbuffer\b", r"solubility product|\bksp\b", r"dissociation constant", r"hess'?s law", r"molar heat capacit|heat capacity", r"kj mol|j mol k", r"spontaneous|exothermic|endothermic", r"conjugate acid|conjugate base", r"hydrolysis.*salt|common ion", r"ideal gas|compressibility"]),
        ("Electrochemistry & Kinetics", [r"molar conductivity", r"nernst", r"faraday", r"electrode potential", r"rate constant", r"activation energy", r"first order|second order|zero order", r"half.?life", r"arrhenius", r"galvanic", r"electrolyte", r"electrolysis", r"voltaic cell|half cell|salt bridge", r"cathode|anode|daniell", r"conductance|kohlrausch", r"rate law|order of reaction|molecularity", r"emf of cell|standard reduction"]),
        ("Coordination & d/f-Block", [r"coordination", r"\bligand\b", r"crystal field", r"lanthanoid|actinoid", r"kmno4|k2cr2o7|dichromate|permanganate", r"spin.?only", r"magnetic moment", r"iupac.*complex", r"chelate", r"unpaired electron", r"low spin|high spin", r"octahedral complex|tetrahedral complex", r"spectrochemical|cfse", r"transition metal|transition element", r"brass|bronze|alloy"]),
        ("s/p-Block & Metallurgy", [r"extraction of", r"metallurgy", r"\bore\b|\bsmelting\b|\broasting\b|calcination|froth floatation", r"borax|diborane|silicate", r"halide|halogen|noble gas|xenon", r"\boxide", r"allotrope", r"alkali|alkaline earth", r"aluminium|sodium|calcium|phosphorus|sulphur|nitrogen|chlorine|bromine|iodine|fluorine|silicon|carbon|boron", r"flame test|green.*gas|ki.?starch|salt analysis|cation|anion|precipitate", r"autoioniz|interhalogen"]),
        ("Hydrocarbons & Haloalkanes", [r"\bsn1\b|\bsn2\b", r"markovnikov", r"ozonolysis", r"alkene|alkyne|alkane", r"benzyl chloride", r"wurtz", r"friedel.?craft", r"aromatic|benzene", r"carbocation", r"grignard", r"elimination", r"alkyl halide|aryl halide|chloroform", r"kolbe|huckel|dehydrohalogenation", r"peroxide effect|anti.?markovnikov"]),
        ("Alcohols, Carbonyls & Acids", [r"\baldehyde\b|\bketone\b", r"\balcohol\b|\bphenol\b|\bether\b", r"\bacidic strength\b|acidity", r"\baldol\b|\bcannizzaro\b", r"tollens|fehling|iodoform", r"esterification", r"carboxylic", r"reimer.?tiemann", r"lucas", r"decarboxylation", r"ester|acyl|acid chloride|anhydride", r"williamson|cumene|picric", r"oxidation of.*alcohol|kmno4.*alkene", r"haloform|clemmensen|wolff.?kishner"]),
        ("Amines & Biomolecules", [r"\bamine\b|\baniline\b", r"\bdiazonium\b", r"\bvitamin\b", r"\bamino acid\b", r"\bprotein\b|\bpeptide\b", r"\bglucose\b|\bfructose\b|\bsucrose\b|lactose|maltose|starch", r"carbohydrate", r"polymer|nylon|bakelite|teflon", r"nucleic acid|\bdna\b|\brna\b", r"pyridoxine|ascorbic|thiamine|riboflavin", r"gabriel|hoffmann|carbylamine|hinsberg", r"basic strength|basicity", r"enzyme|denaturation|zwitter"]),
        ("General Organic & Isomerism", [r"iupac", r"isomer", r"chiral|enantiomer|diastereomer|optical", r"resonance|inductive|hyperconjugat", r"tautomer", r"conform", r"reaction sequence", r"major product", r"carbons in", r"electrophil|nucleophil", r"free radical|carbanion", r"dumas|kjeldahl|carius|lassaigne", r"steam distillation|chromatograph"]),
    ],
    "Mathematics": [
        ("Sets, Relations & Functions", [r"\brelation\b", r"reflexive|symmetric|transitive|equivalence", r"\bfunction\b", r"domain|codomain|\brange of\b", r"bijective|one.?one|onto|injective|surjective", r"composite function|inverse function", r"\bsets?\b|subset|power set|venn"]),
        ("Algebra, Quadratics & Progressions", [r"quadratic", r"\broots\b", r"arithmetic progression|\bap\b|arithmetic mean", r"geometric progression|\bgp\b|geometric mean", r"harmonic progression|harmonic mean", r"\bseries\b|first.*terms|sum of.*terms", r"binomial|coefficient of.*expansion", r"complex number|imaginary|argand", r"modulus|argument", r"logarithm|\blog\b", r"inequalit", r"partial fraction", r"polynomial"]),
        ("Permutations, Combinations & Probability", [r"probabilit", r"permutat", r"combinat", r"positive integral solution", r"number of ways|ways of arranging|ways of drawing", r"balls.*box|box.*balls|dice|coin|deck|cards", r"bayes|conditional", r"variance|standard deviation|mean deviation|median|mode|frequencies", r"mean of.*data|mean of the"]),
        ("Matrices & Determinants", [r"\bmatrix\b|\bmatrices\b", r"\bdeterminant\b", r"\badjoint\b", r"inverse of.*matrix", r"skew.?symmetric", r"symmetric matrix", r"eigen", r"cramer", r"system of.*equations|linear equations", r"rank of|singular|non.?singular"]),
        ("Trigonometry & Inverse Trig", [r"\bsin\b|\bcos\b|\btan\b|\bcot\b|\bsec\b|\bcosec\b", r"trigonometr", r"inverse trigonometric", r"general solution", r"heights and distances|elevation|depression", r"triangle abc|angle.*triangle|perimeter of triangle", r"radian|degree"]),
        ("Straight Lines & Circles", [r"\bcircle\b", r"straight line|equation of the line|line passing|lines are", r"\bslope\b", r"\bchord\b", r"tangent|normal", r"radical axis", r"\blocus\b", r"centroid|orthocenter|circumcenter|incenter", r"pair of.*line", r"reflected.*mirror|angle.*with the line", r"collinear|distance between|foot of perpendicular|bisector"]),
        ("Conic Sections", [r"\bparabola\b", r"\bellipse\b", r"\bhyperbola\b", r"eccentricity", r"directrix", r"latus rectum", r"\bfocus\b|\bfoci\b", r"asymptote", r"focal chord"]),
        ("Limits, Continuity & Differentiation", [r"\blimit\b|\blim\b", r"continuous|continuity", r"differentiab", r"derivative|differentiat", r"greatest integer function", r"l'?hospital", r"rolle'?s|lagrange|mean value theorem", r"maxima|minima|local maximum|local minimum", r"increasing|decreasing", r"rate of change|subtangent|subnormal"]),
        ("Integration & Differential Equations", [r"\bintegral\b|integrat", r"area.*bounded|area of the region|area \(in square|area enclosed", r"differential equation", r"integrating factor", r"order and degree", r"definite integral", r"curve.*axis"]),
        ("Vectors & 3D Geometry", [r"\bvector\b", r"dot product|cross product|scalar triple", r"coplanar", r"direction cosine|direction ratio", r"shortest distance", r"plane passing through|equation of the plane", r"perpendicular to both", r"projection of|angle between.*planes", r"sphere.*center|origin.*point"]),
    ],
    "Botany": [
        ("Plant Kingdom & Biological Classification", [r"\balgae\b|\bbryophyte|\bpteridophyte|\bgymnosperm|\bangiosperm", r"lichen|\bmycorrhiza|\bfungi\b|ascomycetes|basidiomycetes|phycomycetes|deuteromycetes", r"archaebacteria|eubacteria|cyanobacteria|dinoflagellate|diatom|euglenoid|slime mould|protozoan", r"\bviroid|\bprion|\bvirus|\btaxon|\bherbarium|\bbinomial nomenclature", r"rhodophyceae|phaeophyceae|chlorophyceae|sporang|archegoni|prothallus"]),
        ("Morphology & Anatomy of Flowering Plants", [r"\broot\b|\bstem\b|\bleaf\b|phyllotaxy|venation|aestivation|placentation|inflorescence|cymose|racemose", r"stamen|carpel|ovary|hypogynous|perigynous|epigynous|calyx|corolla|androecium|gynoecium|monocot|dicot", r"\bxylem\b|\bphloem\b|\bcambium\b|meristem|parenchyma|collenchyma|sclerenchyma|stomata|lenticel|cork|periderm|vascular bundle|stele|companion cell|tracheid|vessel element|mesophyll"]),
        ("Cell: The Unit of Life & Cell Cycle", [r"\bmitochondria|\bchloroplast|\bribosome|\blysosome|\bgolgi|\bendoplasmic reticulum|\bcentrosome|\bcentriole|\bvacuole|\bplastid", r"plasma membrane|fluid mosaic|prokaryotic|eukaryotic|mesosome|plasmid|chromatin|nucleolus", r"\bmitosis|\bmeiosis|prophase|metaphase|anaphase|telophase|synapsis|crossing over|chiasmata|pachytene|zygotene|leptotene|diplotene|interphase|cytokinesis|bivalent|polyploidy|cell plate"]),
        ("Photosynthesis & Respiration in Plants", [r"photosynth|\bchlorophyll|\bphotosystem|\bps.?i\b|\bps.?ii\b|\bcalvin cycle|\bc4 pathway|\bc3 plant|rubisco|kranz|photophosphorylation|chemiosmotic", r"\bglycolysis|\bkrebs|\btca cycle|\bfermentation|\brq\b|respiratory quotient|electron transport|pyruvate|acetyl coa|f0.?f1|atp synthase"]),
        ("Plant Growth & Regulators", [r"\bauxin|\bgibberellin|\bcytokinin|\bethylene|\babscisic acid|\baba\b|\biaa\b|photoperiodism|vernalisation|apical dominance|bolting|abscission|parthenocarpy|dormancy|log phase|lag phase"]),
        ("Sexual Reproduction in Flowering Plants", [r"pollen|microspore|megaspore|embryo sac|tapetum|exine|intine|syngamy|triple fusion|double fertilization|endosperm|apomixis|polyembryony", r"pollination|geitonogamy|xenogamy|autogamy|cleistogamous|chasmogamous|filiform apparatus|synergid|antipodal|nucellus"]),
        ("Molecular Basis of Inheritance (Botany)", [r"\bdna\b|\brna\b|transcription|translation|codon|lac operon|okazaki|histone|nucleosome|helicase|polymerase|splicing|capping|polyadenylation|trna|mrna|rrna|purine|pyrimidine|chargaff|semiconservative|meselson|griffith|hershey"]),
        ("Ecosystem, Biodiversity & Organisms", [r"\becosystem|\btrophic|\bfood chain|\bproductivity|\bnpp\b|\bgpp\b|decomposition|humus|detritus|ecological pyramid|succession|pioneer", r"biodiversity|endemism|red data|biosphere|national park|sacred grove|hot.?spot|species.?area", r"population|natality|mortality|carrying capacity|mutualism|commensalism|parasitism|predation|amensalism|eutrophication|bod\b"]),
    ],
    "Zoology": [
        ("Animal Kingdom & Structural Organisation", [r"\bporifera|\bcnidaria|\bcoelenterat|\bctenophora|\bplatyhelminthes|\baschelminthes|\banned?lida|\barthropoda|\bmollusca|\bechinodermata|\bhemichordata|\bchordata", r"notochord|coelom|diploblastic|triploblastic|metamerism|cnidoblast|choanocyte|flame cell|nephridia|malpighian|radula|water vascular|ctenidia", r"epithelium|connective tissue|tendon|ligament|cartilage|bone|adipose|goblet cell|intercalated|cockroach|frog|earthworm|gap junction"]),
        ("Biomolecules (Enzymes & Proteins)", [r"\benzyme|\bsubstrate|\bcoenzyme|\bprosthetic|\bapoenzyme|competitive inhibit|km\b|michaelis", r"amino acid|peptide bond|zwitterion|collagen|rubisco|chitin|cellulose|glycogen|phospholipid|triglyceride|lecithin|secondary structure|quaternary"]),
        ("Breathing, Body Fluids & Circulation", [r"tidal volume|vital capacity|residual volume|spirometer|alveol|oxyhaemoglobin|bohr effect|haldane|carbonic anhydrase|emphysema|asthma", r"\becg\b|qrs complex|cardiac cycle|stroke volume|cardiac output|sa node|av node|purkinje|erythroblastosis|lymph|thrombin|fibrin|platelet|abo blood|rh factor"]),
        ("Excretion, Locomotion & Neural Control", [r"\bnephron|glomerul|\bgfr\b|bowman|henle|jga\b|angiotensin|aldosterone|\badh\b|vasopressin|ureotelic|uricotelic|ammonotelic|dialysis", r"\bsarcomere|\bactin|\bmyosin|troponin|tropomyosin|neuromuscular|synovial|ball and socket|hinge joint|myasthenia|gout|arthritis", r"\bneuron|\bsynapse|resting potential|action potential|depolarization|myelin|schwann|cerebellum|medulla|hypothalamus|cochlea|retina|rhodopsin|organ of corti"]),
        ("Chemical Coordination & Integration", [r"\bhormone|\bpituitary|\bthyroid|\badrenal|\bpancreas|islets of langerhans|\binsulin|\bglucagon|\bparathyroid|calcitonin|melatonin|thymosin|oxytocin|prolactin", r"acromegaly|cretinism|goitre|diabetes|addison|cushing|aldosterone|erythropoietin|gastrin|secretin|cck\b"]),
        ("Human Reproduction & Reproductive Health", [r"spermatogenesis|oogenesis|acrosome|sertoli|leydig|corpus luteum|graafian follicle|menstrual|ovulation|implantation|placenta|parturition|colostrum|morula|blastocyst", r"\biud\b|vasectomy|tubectomy|\bmpt\b|\bivf\b|\bgift\b|\bzift\b|\bicsi\b|amniocentesis|condom|saheli"]),
        ("Principles of Inheritance & Biotechnology", [r"\bmendel|\ballele|test cross|incomplete dominance|codominance|pleiotropy|polygenic|linkage|pedigree|haemophilia|colour blindness|sickle cell|phenylketonuria|thalassemia|down'?s syndrome|turner|klinefelter", r"restriction|ecori|plasmid|pbr322|agrobacterium|pcr\b|taq polymerase|gel electrophoresis|bioreactor|recombinant|bt cotton|gene therapy|ada deficiency|elisa|transgenic|palindromic"]),
        ("Human Health, Disease & Evolution", [r"\bmalaria|plasmodium|sporozoite|typhoid|widal|pneumonia|amoebiasis|ascariasis|filariasis|wuchereria|\baids\b|\bhiv\b|retrovirus|interferon|antibody|igg|iga|ige|active immunity|passive immunity|allergen|carcinogen|metastasis|opioid|cannabinoid", r"\bdarwin|natural selection|hardy.?weinberg|homologous|analogous|adaptive radiation|genetic drift|founder effect|industrial melanism|ramapithecus|australopithecus|homo habilis|neanderthal"]),
    ],
}


from supabase_store import is_supabase_enabled, sb_delete, sb_insert, sb_select


def _is_ro_pyq() -> bool:
    return os.environ.get("VERCEL") == "1" or os.environ.get("PYQ_READ_ONLY") == "1"


def _conn() -> sqlite3.Connection:
    if _is_ro_pyq():
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro&immutable=1", uri=True, timeout=30)
    else:
        c = sqlite3.connect(str(DB_PATH), timeout=30)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    if _is_ro_pyq():
        return
    with _DB_LOCK, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS papers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam TEXT NOT NULL,
                year TEXT NOT NULL,
                shift TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                filename TEXT NOT NULL,
                rel_path TEXT NOT NULL UNIQUE,
                folder_year TEXT NOT NULL DEFAULT '',
                size_bytes INTEGER NOT NULL,
                sha256_prefix TEXT NOT NULL DEFAULT '',
                is_duplicate INTEGER NOT NULL DEFAULT 0,
                is_portal_pdf INTEGER NOT NULL DEFAULT 0,
                note TEXT NOT NULL DEFAULT '',
                page_count INTEGER NOT NULL DEFAULT 0,
                answer_key_count INTEGER NOT NULL DEFAULT 0,
                question_count INTEGER NOT NULL DEFAULT 0,
                indexed INTEGER NOT NULL DEFAULT 0,
                indexed_at REAL
            );
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                paper_id INTEGER NOT NULL,
                exam TEXT NOT NULL,
                year TEXT NOT NULL,
                shift TEXT NOT NULL DEFAULT '',
                q_num INTEGER NOT NULL,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                page_num INTEGER NOT NULL DEFAULT 1,
                text TEXT NOT NULL,
                answer_key TEXT NOT NULL DEFAULT '',
                UNIQUE(paper_id, q_num),
                FOREIGN KEY(paper_id) REFERENCES papers(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_q_lookup ON questions(exam, subject, topic, year);
            CREATE TABLE IF NOT EXISTS generated_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam TEXT NOT NULL,
                subject TEXT NOT NULL,
                topic TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                question_text TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_option_number INTEGER NOT NULL,
                correct_answer TEXT NOT NULL,
                explanation TEXT NOT NULL,
                golden_rule TEXT NOT NULL,
                reference_sources_json TEXT NOT NULL,
                openai_cost_usd REAL NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            """
        )


def _fast_sha_prefix(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()[:16]


def _parse_shift_label(filename: str) -> str:
    m = re.search(r"\(([^)]+)\)", filename)
    if m:
        return m.group(1).replace("+", " ").strip()
    m2 = re.search(r"QPK_(\d+[A-Z]+_[A-Z]+\d{4}_SHIFT_\d)", filename, re.I)
    if m2:
        return m2.group(1).replace("_", " ").title()
    if filename.upper().startswith("NEET_"):
        parts = []
        mp = re.search(r"(Phase_\d|Re_Exam)", filename, re.I)
        if mp:
            parts.append(mp.group(1).replace("_", " "))
        mc = re.search(r"Code_([A-Za-z0-9_]+?)(?:_?$)", Path(filename).stem, re.I)
        if mc:
            parts.append("Code " + mc.group(1).replace("_", " ").strip())
        if parts:
            return " • ".join(parts)
    return "Full Paper"


def sync_papers_inventory(force: bool = False) -> dict[str, Any]:
    """Scan all 4 exam folders and upsert every PDF (deduplicating via exact SHA-256)."""
    init_db()
    with _DB_LOCK, _conn() as c:
        existing_cnt = c.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
        if existing_cnt > 0 and not force:
            return get_archive_summary()

    rows = []
    seen_hashes: set[str] = set()
    for exam, folder in EXAM_FOLDERS.items():
        if not folder.exists():
            continue
        for pdf in sorted(folder.rglob("*.pdf")):
            size = pdf.stat().st_size
            rel = str(pdf.relative_to(ROOT_DIR)).replace("\\", "/")
            ym_file = re.search(r"(20\d{2})", pdf.name)
            ym_dir = re.search(r"(20\d{2})", pdf.parent.name)
            year = ym_file.group(1) if ym_file else (ym_dir.group(1) if ym_dir else "Unknown")
            folder_year = ym_dir.group(1) if ym_dir else ""
            # Fix exam label for stray TS paper inside AP EAMCET 2019 folder & NEET_FULL folder
            actual_exam = "NEET" if exam == "NEET_FULL" else exam
            if pdf.name.upper().startswith("TS+") and exam == "AP EAMCET":
                actual_exam = "TS EAMCET"
                note = "Misplaced TS EAMCET paper inside AP folder"
            elif exam == "NEET_FULL":
                note = "Full NEET paper (Physics, Chemistry, Botany & Zoology)"
            elif exam == "NEET":
                note = "Physics & Chemistry only (Biology not in PDF)"
            elif pdf.name.upper().startswith("QPK_"):
                note = "Official APSCHE portal web-print PDF (green/red highlighted keys)"
            elif folder_year and ym_file and folder_year != year:
                note = f"Stored in '{pdf.parent.name}' folder; actual paper is {year}"
            else:
                note = ""

            sha = _fast_sha_prefix(pdf)
            is_dup = 1 if sha in seen_hashes else 0
            seen_hashes.add(sha)
            is_portal = 1 if pdf.name.upper().startswith("QPK_") else 0
            shift = _parse_shift_label(pdf.name)
            title = (
                pdf.stem.replace("+", " ")
                .replace(" - MathonGo", "")
                .replace("Previous Year Paper with Answer Keys", "")
                .strip(" -")
            )
            if is_portal:
                title = f"AP EAMCET 2026 ({shift})"

            rows.append((actual_exam, year, shift, title, pdf.name, rel, folder_year, size, sha, is_dup, is_portal, note))

    with _DB_LOCK, _conn() as c:
        for r in rows:
            c.execute(
                """
                INSERT INTO papers (exam, year, shift, title, filename, rel_path, folder_year, size_bytes, sha256_prefix, is_duplicate, is_portal_pdf, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(rel_path) DO UPDATE SET
                    exam=excluded.exam, year=excluded.year, shift=excluded.shift,
                    title=excluded.title, folder_year=excluded.folder_year,
                    size_bytes=excluded.size_bytes, sha256_prefix=excluded.sha256_prefix,
                    is_duplicate=excluded.is_duplicate, is_portal_pdf=excluded.is_portal_pdf, note=excluded.note
                """,
                r,
            )
    return get_archive_summary()


def _score_subject_keywords(subj: str, text: str) -> int:
    low = text.lower()
    return sum(1 for _, pats in TOPIC_RULES.get(subj, []) for pat in pats if re.search(pat, low))


def classify_neet_full_subject(body: str, section_hint: str, q_num: int, total_q: int) -> str:
    """Classify full 180/200-Q NEET papers into Physics, Chemistry, Botany, or Zoology."""
    low = body.lower()
    # Direct strong keyword scoring first (critical because NEET booklet codes shuffle subject order!)
    scores = {
        "Botany": _score_subject_keywords("Botany", low),
        "Zoology": _score_subject_keywords("Zoology", low),
        "Chemistry": _score_subject_keywords("Chemistry", low),
        "Physics": _score_subject_keywords("Physics", low),
    }
    best_s, best_sc = max(scores.items(), key=lambda x: x[1])
    if best_sc >= 1:
        # Handle Botany vs Zoology tie using section header hint if available
        if section_hint in {"Botany", "Zoology"} and best_s in {"Botany", "Zoology"} and scores[section_hint] == best_sc:
            return section_hint
        if section_hint in {"Physics", "Chemistry", "Botany", "Zoology"} and scores[section_hint] >= best_sc:
            return section_hint
        return best_s
    if section_hint in {"Physics", "Chemistry", "Botany", "Zoology"}:
        return section_hint
    if total_q > 100:
        if q_num <= 45:
            return "Physics"
        if q_num <= 90:
            return "Chemistry"
        if q_num <= 135:
            return "Botany"
        return "Zoology"
    return "Physics" if q_num <= 45 else "Chemistry"


def classify_subject(exam: str, q_num: int, total_q: int, text: str, section_hint: str = "") -> str:
    if exam == "JEE":
        if total_q <= 76:
            return "Physics" if q_num <= 25 else ("Chemistry" if q_num <= 50 else "Mathematics")
        return "Physics" if q_num <= 30 else ("Chemistry" if q_num <= 60 else "Mathematics")
    if exam in {"AP EAMCET", "TS EAMCET"}:
        return "Physics" if q_num <= 40 else ("Chemistry" if q_num <= 80 else "Mathematics")
    if exam == "NEET":
        if total_q > 100 or section_hint in {"Botany", "Zoology", "Biology"}:
            return classify_neet_full_subject(text, section_hint, q_num, total_q)
        half = total_q // 2 if total_q >= 80 else 45
        return "Physics" if q_num <= half else "Chemistry"
    return "Physics"


def classify_topic(subject: str, text: str) -> str:
    low = text.lower()
    best_topic = f"General {subject}"
    best_score = 0
    for topic, patterns in TOPIC_RULES.get(subject, []):
        score = sum(1 for pat in patterns if re.search(pat, low))
        if score > best_score:
            best_score = score
            best_topic = topic
    return best_topic


def index_paper(paper_id: int) -> dict[str, Any]:
    """Parse all questions + answer keys from one PDF and store them in SQLite."""
    with _DB_LOCK, _conn() as c:
        row = c.execute("SELECT * FROM papers WHERE id=?", (paper_id,)).fetchone()
    if not row:
        raise ValueError(f"Paper {paper_id} not found.")

    pdf_path = ROOT_DIR / row["rel_path"]
    if not pdf_path.exists():
        raise FileNotFoundError(str(pdf_path))

    if str(row["rel_path"]).startswith("Neet'/"):
        import pymupdf
        doc = pymupdf.open(str(pdf_path))
        try:
            num_pages = len(doc)
            page_texts = [(doc[i].get_text("text") or "") for i in range(num_pages)]
        finally:
            doc.close()
        total_chars = sum(len(t.strip()) for t in page_texts)
        if total_chars < 400:
            with _DB_LOCK, _conn() as c:
                c.execute(
                    "UPDATE papers SET page_count=?, note=?, indexed=1, indexed_at=? WHERE id=?",
                    (num_pages, "Scanned image PDF (open original PDF to view)", time.time(), paper_id),
                )
            return {"paper_id": paper_id, "pages": num_pages, "questions_indexed": 0, "answer_keys": 0, "note": "Scanned PDF (no text layer)."}

        offsets: list[tuple[int, int]] = []
        full_parts: list[str] = []
        pos = 0
        for idx, pt in enumerate(page_texts):
            offsets.append((pos, idx + 1))
            full_parts.append(pt + "\n")
            pos += len(pt) + 1
        full_txt = "".join(full_parts)

        def _pg_for(cp: int) -> int:
            pg = 1
            for st, pnum in offsets:
                if cp >= st:
                    pg = pnum
                else:
                    break
            return pg

        # Track section headings & question markers sequentially (1..200) ignoring step "1." inside solutions
        sec_positions = [
            (m.start(), m.group(1).title())
            for m in re.finditer(r"(?m)^\s*(PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY|BIOLOGY)\b", full_txt, re.I)
        ]

        def _sec_for(cp: int) -> str:
            cur = ""
            for sp, sn in sec_positions:
                if sp <= cp:
                    cur = sn
                else:
                    break
            return cur

        sol_starts = [
            m.start()
            for m in re.finditer(r"(?m)^(?:Solution\s*:|Sol\.\s|Answer\s*\()", full_txt)
        ]

        def _in_solution(cp: int) -> bool:
            # Find nearest prior Q start vs Solution start
            for sp in reversed(sol_starts):
                if sp <= cp:
                    # Check if there is a clear "(4)" or "(D)" after sp? No, just verify it's right inside a solution block
                    snippet = full_txt[sp:cp]
                    if "(1)" not in snippet and "(A)" not in snippet and len(snippet) < 1400:
                        return True
                    break
            return False

        raw_q = list(re.finditer(r"(?m)^\s*(?:Q\.?\s*)?(\d{1,3})\.(?!\d)\s*", full_txt))
        seen_q: set[int] = set()
        q_matches = []
        for m in raw_q:
            qn = int(m.group(1))
            if not (1 <= qn <= 200) or qn in seen_q:
                continue
            # Ensure block actually has options/answer nearby and isn't a tiny numbered step inside Solution
            ahead = full_txt[m.start() : m.start() + 1800]
            has_opts = bool(re.search(r"\(\s*1\s*\)", ahead) and re.search(r"\(\s*4\s*\)", ahead)) or bool(
                re.search(r"\(\s*A\s*\)", ahead) and re.search(r"\(\s*D\s*\)", ahead)
            )
            if not has_opts and _in_solution(m.start()):
                continue
            # Ensure previous question has either ended with Answer/Solution or options appeared
            if q_matches and not has_opts:
                continue
            seen_q.add(qn)
            q_matches.append((qn, m))

        total_q = max((qn for qn, _ in q_matches), default=180)
        q_rows = []
        ak_cnt = 0
        for i, (qn, m) in enumerate(q_matches):
            end = q_matches[i + 1][1].start() if i + 1 < len(q_matches) else len(full_txt)
            raw_block = full_txt[m.end() : end]
            # Extract inline Answer Key before stripping Solution!
            ak = ""
            m_ans = re.search(r"(?:Correct\s+Answer|Answer|Solution)\s*:?\s*\(\s*([1-4A-Da-d])\s*\)", raw_block, re.I)
            if not m_ans:
                m_ans = re.search(r"Hence\s+option\s+\(\s*([A-Da-d1-4])\s*\)", raw_block, re.I)
            if m_ans:
                ak = f"({m_ans.group(1).upper()})"
                ak_cnt += 1
            # Cut Solution/Answer tail cleanly so CBT stem/options never leak the solution!
            q_only = re.split(r"(?m)^(?:Correct\s+Answer\s*:|Answer\s*\(|Solution\s*:|Sol\.\s|Quick\s+Tip\s*:)", raw_block, maxsplit=1)[0]
            body = re.sub(r"\s+", " ", q_only).strip()
            body = re.sub(r"NEET Re-Exam 20\d{2}.*$", "", body).strip()
            if len(body) > 900:
                body = body[:900].rstrip() + "..."
            sec_hint = _sec_for(m.start())
            subject = classify_neet_full_subject(body, sec_hint, qn, total_q)
            topic = classify_topic(subject, body)
            pnum = _pg_for(m.start())
            q_rows.append((paper_id, row["exam"], row["year"], row["shift"], qn, subject, topic, pnum, body, ak))

        with _DB_LOCK, _conn() as c:
            c.execute("DELETE FROM questions WHERE paper_id=?", (paper_id,))
            c.executemany(
                """
                INSERT OR REPLACE INTO questions (paper_id, exam, year, shift, q_num, subject, topic, page_num, text, answer_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                q_rows,
            )
            c.execute(
                "UPDATE papers SET page_count=?, answer_key_count=?, question_count=?, indexed=1, indexed_at=? WHERE id=?",
                (num_pages, ak_cnt, len(q_rows), time.time(), paper_id),
            )
        return {"paper_id": paper_id, "pages": num_pages, "questions_indexed": len(q_rows), "answer_keys": ak_cnt}

    reader = PdfReader(str(pdf_path), strict=False)
    num_pages = len(reader.pages)

    if row["is_portal_pdf"]:
        with _DB_LOCK, _conn() as c:
            c.execute(
                "UPDATE papers SET page_count=?, indexed=1, indexed_at=? WHERE id=?",
                (num_pages, time.time(), paper_id),
            )
        return {"paper_id": paper_id, "pages": num_pages, "questions_indexed": 0, "answer_keys": 0, "note": "Portal PDF (image/styled options); open PDF directly."}

    # Answer key parsing from last 2 pages
    ak_map: dict[int, str] = {}
    tail_txt = "\n".join((reader.pages[i].extract_text() or "") for i in range(max(0, num_pages - 2), num_pages))
    m_ak = re.search(r"ANSW\s*ER\s*KEYS(.*)", tail_txt, re.S | re.I)
    if m_ak:
        for qn, ans in re.findall(r"(\d{1,3})\.\s*(\(\d\)|-?\d+(?:\.\d+)?)", m_ak.group(1)):
            ak_map[int(qn)] = ans

    # Track page offsets while building full text so every question records its exact PDF page number!
    page_texts = [(reader.pages[i].extract_text() or "") for i in range(num_pages)]
    offsets: list[tuple[int, int]] = []
    full_parts = []
    pos = 0
    for idx, pt in enumerate(page_texts):
        offsets.append((pos, idx + 1))
        full_parts.append(pt + "\n")
        pos += len(pt) + 1
    full_txt = "".join(full_parts)

    def page_for_offset(char_pos: int) -> int:
        pg = 1
        for start, pnum in offsets:
            if char_pos >= start:
                pg = pnum
            else:
                break
        return pg

    # Exclude answer keys tail from question regex matches
    ak_start = full_txt.lower().rfind("answ")
    search_txt = full_txt[:ak_start] if ak_start > len(full_txt) * 0.6 else full_txt

    raw_matches = list(re.finditer(r"(?:^|\n)\s*Q(\d{1,3})\.\s*", search_txt))
    # Deduplicate sequential Q numbers (keep first occurrence of each number)
    seen_q: set[int] = set()
    matches = []
    for m in raw_matches:
        qn = int(m.group(1))
        if 1 <= qn <= 200 and qn not in seen_q:
            seen_q.add(qn)
            matches.append((qn, m))

    total_q = max((qn for qn, _ in matches), default=len(ak_map) or 90)
    q_rows = []
    for i, (qn, m) in enumerate(matches):
        end = matches[i + 1][1].start() if i + 1 < len(matches) else len(search_txt)
        body = re.sub(r"\s+", " ", search_txt[m.end() : end]).strip()
        # Strip trailing MathonGo footer noise
        body = re.sub(r"(?:JEE Main|AP EAMCET|TS EAMCET|NEET)\s+20\d{2}.*$", "", body).strip()
        if len(body) > 900:
            body = body[:900].rstrip() + "..."
        subject = classify_subject(row["exam"], qn, total_q, body)
        topic = classify_topic(subject, body)
        pnum = page_for_offset(m.start())
        q_rows.append((paper_id, row["exam"], row["year"], row["shift"], qn, subject, topic, pnum, body, ak_map.get(qn, "")))

    with _DB_LOCK, _conn() as c:
        c.execute("DELETE FROM questions WHERE paper_id=?", (paper_id,))
        c.executemany(
            """
            INSERT OR REPLACE INTO questions (paper_id, exam, year, shift, q_num, subject, topic, page_num, text, answer_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            q_rows,
        )
        c.execute(
            "UPDATE papers SET page_count=?, answer_key_count=?, question_count=?, indexed=1, indexed_at=? WHERE id=?",
            (num_pages, len(ak_map), len(q_rows), time.time(), paper_id),
        )
    return {"paper_id": paper_id, "pages": num_pages, "questions_indexed": len(q_rows), "answer_keys": len(ak_map)}


def get_archive_summary() -> dict[str, Any]:
    init_db()
    with _DB_LOCK, _conn() as c:
        exams = c.execute(
            """
            SELECT exam,
                   SUM(CASE WHEN is_duplicate=0 THEN 1 ELSE 0 END) AS unique_papers,
                   SUM(CASE WHEN is_duplicate=1 THEN 1 ELSE 0 END) AS duplicates,
                   SUM(CASE WHEN is_duplicate=0 AND indexed=1 THEN 1 ELSE 0 END) AS indexed_papers,
                   SUM(CASE WHEN is_duplicate=0 THEN question_count ELSE 0 END) AS indexed_questions
            FROM papers GROUP BY exam ORDER BY unique_papers DESC
            """
        ).fetchall()
        total_q = c.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        total_gen = c.execute("SELECT COUNT(*) FROM generated_questions").fetchone()[0]
    return {
        "exams": [dict(r) for r in exams],
        "total_unique_papers": sum(r["unique_papers"] for r in exams),
        "total_duplicates": sum(r["duplicates"] for r in exams),
        "total_indexed_papers": sum(r["indexed_papers"] for r in exams),
        "total_indexed_questions": total_q,
        "total_generated_questions": total_gen,
    }


def list_papers_db(exam: str = "", year: str = "", search: str = "", include_duplicates: bool = False) -> dict[str, Any]:
    init_db()
    clauses = ["1=1"]
    params: list[Any] = []
    if not include_duplicates:
        clauses.append("is_duplicate=0")
    if exam:
        clauses.append("exam=?")
        params.append(exam)
    if year:
        clauses.append("year=?")
        params.append(year)
    if search:
        clauses.append("(title LIKE ? OR shift LIKE ? OR filename LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like, like])

    with _DB_LOCK, _conn() as c:
        rows = c.execute(
            f"SELECT * FROM papers WHERE {' AND '.join(clauses)} ORDER BY exam, year DESC, title",
            params,
        ).fetchall()
        years_raw = c.execute(
            "SELECT DISTINCT exam, year FROM papers WHERE is_duplicate=0 ORDER BY year DESC"
        ).fetchall()

    years_by_exam: dict[str, list[str]] = {}
    for r in years_raw:
        years_by_exam.setdefault(r["exam"], []).append(r["year"])

    return {"papers": [dict(r) for r in rows], "total": len(rows), "years_by_exam": years_by_exam}


def get_topics_catalog(exam: str = "", subject: str = "") -> list[dict[str, Any]]:
    init_db()
    clauses = ["1=1"]
    params: list[Any] = []
    if exam:
        clauses.append("exam=?")
        params.append(exam)
    if subject:
        clauses.append("subject=?")
        params.append(subject)
    with _DB_LOCK, _conn() as c:
        rows = c.execute(
            f"""
            SELECT exam, subject, topic, COUNT(*) AS count, GROUP_CONCAT(DISTINCT year) AS years
            FROM questions WHERE {' AND '.join(clauses)}
            GROUP BY exam, subject, topic
            ORDER BY count DESC, topic
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def search_questions(
    exam: str = "",
    subject: str = "",
    topic: str = "",
    year: str = "",
    paper_id: int | None = None,
    q: str = "",
    limit: int = 40,
    offset: int = 0,
) -> dict[str, Any]:
    init_db()
    clauses = ["1=1"]
    params: list[Any] = []
    if exam:
        clauses.append("q.exam=?")
        params.append(exam)
    if subject:
        clauses.append("q.subject=?")
        params.append(subject)
    if topic:
        clauses.append("q.topic=?")
        params.append(topic)
    if year:
        clauses.append("q.year=?")
        params.append(year)
    if paper_id:
        clauses.append("q.paper_id=?")
        params.append(paper_id)
    if q:
        clauses.append("q.text LIKE ?")
        params.append(f"%{q}%")

    where = " AND ".join(clauses)
    with _DB_LOCK, _conn() as c:
        total = c.execute(f"SELECT COUNT(*) FROM questions q WHERE {where}", params).fetchone()[0]
        rows = c.execute(
            f"""
            SELECT q.*, p.rel_path, p.title AS paper_title
            FROM questions q
            JOIN papers p ON p.id = q.paper_id
            WHERE {where}
            ORDER BY q.year DESC, q.paper_id, q.q_num
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return {"total": total, "questions": [dict(r) for r in rows]}


def pick_reference_questions(exam: str, subject: str, topic: str, count: int = 3) -> list[dict[str, Any]]:
    """Fetch real PYQs matching exam + subject + topic (falling back cleanly to subject or exam)."""
    init_db()
    with _DB_LOCK, _conn() as c:
        rows = c.execute(
            """
            SELECT q.*, p.rel_path, p.title AS paper_title FROM questions q
            JOIN papers p ON p.id = q.paper_id
            WHERE q.exam=? AND q.subject=? AND q.topic=? AND length(q.text) > 55
            ORDER BY q.year DESC, RANDOM() LIMIT ?
            """,
            (exam, subject, topic, count),
        ).fetchall()
        if len(rows) < count:
            more = c.execute(
                """
                SELECT q.*, p.rel_path, p.title AS paper_title FROM questions q
                JOIN papers p ON p.id = q.paper_id
                WHERE q.subject=? AND q.topic=? AND length(q.text) > 55
                ORDER BY q.year DESC, RANDOM() LIMIT ?
                """,
                (subject, topic, count - len(rows)),
            ).fetchall()
            rows = list(rows) + list(more)
    return [dict(r) for r in rows[:count]]


def save_generated_questions(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import json
    if is_supabase_enabled():
        saved = []
        now = time.time()
        for it in items:
            row = sb_insert(
                "sv_generated_questions",
                {
                    "exam": it["exam"],
                    "subject": it["subject"],
                    "topic": it["topic"],
                    "difficulty": it["difficulty"],
                    "question": it["question_text"],
                    "question_text": it["question_text"],
                    "options_json": json.dumps(it["options"], ensure_ascii=False),
                    "correct_option_number": int(it["correct_option_number"]),
                    "correct_answer": it["correct_answer"],
                    "explanation": it["explanation"],
                    "golden_rule": it["golden_rule"],
                    "reference_sources_json": json.dumps(it.get("reference_sources", []), ensure_ascii=False),
                    "openai_cost_usd": float(it.get("openai_cost_usd", 0.0)),
                    "total_tokens": int(it.get("total_tokens", 0)),
                    "created_at": now,
                },
            )
            it_copy = dict(it)
            it_copy["id"] = row.get("id")
            saved.append(it_copy)
        return saved
    init_db()
    saved = []
    with _DB_LOCK, _conn() as c:
        for it in items:
            cur = c.execute(
                """
                INSERT INTO generated_questions
                (exam, subject, topic, difficulty, question_text, options_json, correct_option_number, correct_answer,
                 explanation, golden_rule, reference_sources_json, openai_cost_usd, total_tokens, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    it["exam"],
                    it["subject"],
                    it["topic"],
                    it["difficulty"],
                    it["question_text"],
                    json.dumps(it["options"], ensure_ascii=False),
                    int(it["correct_option_number"]),
                    it["correct_answer"],
                    it["explanation"],
                    it["golden_rule"],
                    json.dumps(it.get("reference_sources", []), ensure_ascii=False),
                    float(it.get("openai_cost_usd", 0.0)),
                    int(it.get("total_tokens", 0)),
                    time.time(),
                ),
            )
            it_copy = dict(it)
            it_copy["id"] = cur.lastrowid
            saved.append(it_copy)
    return saved


def list_generated_questions(exam: str = "", subject: str = "", limit: int = 50) -> list[dict[str, Any]]:
    import json
    if is_supabase_enabled():
        filters: dict[str, str] = {}
        if exam:
            filters["exam"] = f"eq.{exam}"
        if subject:
            filters["subject"] = f"eq.{subject}"
        rows = sb_select("sv_generated_questions", filters, order="created_at.desc", limit=limit)
        out = []
        for d in rows:
            d = dict(d)
            d["options"] = json.loads(d.pop("options_json", "[]") or "[]")
            d["reference_sources"] = json.loads(d.pop("reference_sources_json", "[]") or "[]")
            if not d.get("question_text") and d.get("question"):
                d["question_text"] = d["question"]
            out.append(d)
        return out
    init_db()
    clauses = ["1=1"]
    params: list[Any] = []
    if exam:
        clauses.append("exam=?")
        params.append(exam)
    if subject:
        clauses.append("subject=?")
        params.append(subject)
    with _DB_LOCK, _conn() as c:
        rows = c.execute(
            f"SELECT * FROM generated_questions WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT ?",
            [*params, limit],
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["options"] = json.loads(d.pop("options_json"))
        d["reference_sources"] = json.loads(d.pop("reference_sources_json"))
        out.append(d)
    return out


def delete_generated_question(qid: int) -> None:
    if is_supabase_enabled():
        sb_delete("sv_generated_questions", {"id": f"eq.{int(qid)}"})
        return
    with _DB_LOCK, _conn() as c:
        c.execute("DELETE FROM generated_questions WHERE id=?", (qid,))


def seed_starter_index(per_exam: int = 2) -> dict[str, Any]:
    """Quickly index recent compact papers from each exam so topic search works immediately."""
    sync_papers_inventory(force=False)
    indexed = []
    for exam in ["JEE", "AP EAMCET", "TS EAMCET", "NEET"]:
        with _DB_LOCK, _conn() as c:
            picks = c.execute(
                """
                SELECT id, title, size_bytes FROM papers
                WHERE exam=? AND is_duplicate=0 AND is_portal_pdf=0 AND indexed=0 AND size_bytes < 10000000
                ORDER BY year DESC, size_bytes ASC LIMIT ?
                """,
                (exam, per_exam),
            ).fetchall()
        for p in picks:
            print(f"  Indexing {exam}: {p['title']} ({p['size_bytes']/1024/1024:.2f} MB)...", flush=True)
            res = index_paper(p["id"])
            print(f"    -> {res['questions_indexed']} Qs, {res['answer_keys']} keys", flush=True)
            indexed.append({"exam": exam, "title": p["title"], **res})
    return {"newly_indexed": indexed, "summary": get_archive_summary()}


if __name__ == "__main__":
    t0 = time.time()
    print("Syncing inventory...", flush=True)
    inv = sync_papers_inventory(force=True)
    print("Inventory:", inv, flush=True)
    print("Indexing starter 2 compact recent papers per exam (8 papers)...", flush=True)
    res = seed_starter_index(per_exam=2)
    print(f"Done in {time.time() - t0:.1f}s", flush=True)
    print("Summary:", res["summary"], flush=True)
    print("Top topics:", get_topics_catalog()[:12], flush=True)
