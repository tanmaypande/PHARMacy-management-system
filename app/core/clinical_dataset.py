"""
Validated Clinical Decision Support Reference Dataset:
- Established Drug-Drug Interaction (DDI) pairs (BNF / FDA Prescribing References)
- Beta-lactam, Sulfonamide, NSAID, Macrolide, Fluoroquinolone & Statin Cross-Allergy Class Map
- ISMP Look-Alike Sound-Alike (LASA) & High-Alert Medication Registry
"""
from typing import Dict, List, Tuple

# Each tuple: (ingredient_a, ingredient_b, severity, clinical_effect, management_recommendation, evidence_source)
VALIDATED_DDI_DATASET: List[Tuple[str, str, str, str, str, str]] = [
    ("warfarin", "aspirin", "Critical", "Markedly increased risk of severe gastrointestinal and intracranial hemorrhage via additive antiplatelet + anticoagulant effects.", "Avoid concurrent use unless specifically indicated (e.g., mechanical valve) with close INR monitoring.", "FDA / BNF Anticoagulant Interaction Standard"),
    ("warfarin", "ibuprofen", "Critical", "NSAID inhibition of platelet aggregation and gastric mucosal erosion sharply increases major bleeding risk with warfarin.", "Avoid combination; prefer paracetamol for analgesia and monitor INR if unavoidable.", "BNF / FDA NSAID-Warfarin Interaction"),
    ("warfarin", "diclofenac", "Critical", "Increased gastrointestinal bleeding and anticoagulant potentiation.", "Avoid concomitant NSAID; use safer non-NSAID analgesic under prescriber guidance.", "BNF NSAID Interaction Reference"),
    ("warfarin", "metronidazole", "Major", "Metronidazole inhibits CYP2C9 metabolism of S-warfarin, markedly elevating INR and bleeding risk.", "Monitor INR closely within 48–72 hours; prescriber dose adjustment often required.", "FDA Prescribing Information (Warfarin)"),
    ("warfarin", "amoxicillin", "Moderate", "Broad-spectrum penicillins may alter gut flora vitamin K synthesis and modestly elevate INR.", "Advise patient to report bruising/bleeding and monitor INR during antibiotic course.", "BNF Antibacterial-Warfarin Interaction"),
    ("warfarin", "ciprofloxacin", "Major", "Inhibits CYP1A2/clearance of warfarin causing supratherapeutic INR and hemorrhage.", "Check INR closely or consider alternative antibiotic class.", "FDA Label Warning"),
    ("warfarin", "fluconazole", "Critical", "Potent CYP2C9 inhibition causes dangerous warfarin accumulation and life-threatening bleeding.", "Avoid or reduce warfarin dose substantially with frequent INR checks.", "FDA / BNF Antifungal Warning"),
    ("nitroglycerin", "sildenafil", "Contraindicated", "Synergistic cGMP-mediated vasodilation causes profound, potentially fatal systemic hypotension.", "CONTRAINDICATED: Do not dispense together under any circumstance.", "FDA Boxed Contraindication"),
    ("isosorbide", "sildenafil", "Contraindicated", "Severe life-threatening hypotension when nitrates are combined with PDE-5 inhibitors.", "CONTRAINDICATED: Hard-stop required; contact prescriber immediately.", "FDA Contraindication"),
    ("nitroglycerin", "tadalafil", "Contraindicated", "Severe, prolonged hypotension risk lasting up to 48 hours.", "CONTRAINDICATED: Do not dispense simultaneously.", "FDA Contraindication"),
    ("lisinopril", "spironolactone", "Major", "Additive potassium retention causes dangerous hyperkalemia and cardiac arrhythmias.", "Monitor serum potassium and renal function closely; confirm prescriber intent.", "BNF / ESC Heart Failure Guideline"),
    ("enalapril", "spironolactone", "Major", "High risk of severe hyperkalemia when ACE inhibitor is combined with potassium-sparing diuretic.", "Verify serum electrolytes and renal status before dispensing.", "BNF / FDA Label"),
    ("atorvastatin", "clarithromycin", "Major", "CYP3A4 inhibition increases systemic statin exposure, risking severe myopathy and rhabdomyolysis.", "Temporarily suspend statin during macrolide course or switch to azithromycin per prescriber.", "FDA Statin Safety Communication"),
    ("simvastatin", "clarithromycin", "Contraindicated", "Severe rhabdomyolysis risk due to strong CYP3A4 blockade.", "CONTRAINDICATED: Hold simvastatin or request non-interacting macrolide.", "FDA Contraindication"),
    ("simvastatin", "amlodipine", "Moderate", "Amlodipine increases simvastatin levels, elevating myopathy risk above 20 mg daily.", "Confirm simvastatin dose does not exceed 20 mg/day with prescriber.", "FDA Simvastatin Dosing Restriction"),
    ("fluoxetine", "tramadol", "Critical", "Serotonin toxicity (Serotonin Syndrome) and lowered seizure threshold.", "Avoid combination; alert pharmacist/prescriber for safer analgesic alternative.", "FDA Serotonergic Risk Warning"),
    ("sertraline", "tramadol", "Critical", "Risk of life-threatening serotonin syndrome, autonomic instability, and seizures.", "Do not dispense without explicit prescriber confirmation and counseling.", "FDA Serotonergic Interaction Warning"),
    ("digoxin", "amiodarone", "Major", "P-glycoprotein inhibition doubles digoxin concentration causing bradycardia and toxicity.", "Usually requires ~50% digoxin dose reduction and TDM level check.", "BNF Cardiac Glycoside Interaction"),
    ("lithium", "ibuprofen", "Major", "NSAIDs reduce renal lithium clearance, precipitating acute lithium neurotoxicity.", "Avoid NSAIDs in lithium patients; advise prescriber review.", "FDA Lithium Boxed Guidance"),
    ("methotrexate", "ibuprofen", "Critical", "Reduced renal elimination of methotrexate leading to severe pancytopenia and mucositis.", "Avoid NSAIDs with high/moderate-dose methotrexate; confirm specialist monitoring.", "FDA / BNF Cytotoxic Interaction"),
    ("ciprofloxacin", "theophylline", "Major", "Strong CYP1A2 inhibition causes toxic theophylline serum levels (seizures/arrhythmias).", "Use alternative antibiotic or monitor theophylline levels closely.", "FDA Quinolone Interaction"),
    ("azithromycin", "amiodarone", "Major", "Additive QT-interval prolongation risking Torsades de Pointes arrhythmia.", "Avoid in high-risk cardiac patients; verify ECG/prescriber authorization.", "CredibleMeds / FDA QT Warning"),
    ("azithromycin", "ondansetron", "Major", "Additive QT-interval prolongation risk in susceptible patients.", "Review cardiac risk factors and counsel on palpitations/syncope.", "BNF QT Prolongation Alert"),
    ("clopidogrel", "omeprazole", "Major", "CYP2C19 inhibition reduces bioactivation of clopidogrel, impairing antiplatelet protection.", "Consider pantoprazole instead of omeprazole/esomeprazole per prescriber.", "FDA Clopidogrel Boxed Note"),
    ("metformin", "ciprofloxacin", "Moderate", "Fluoroquinolones can precipitate severe hypoglycemia or hyperglycemia alongside metformin.", "Counsel patient on blood glucose monitoring during antibiotic therapy.", "FDA Fluoroquinolone Dysglycemia Warning"),
]

# Validated allergen keyword / pharmacological class groups for cross-reactivity detection
ALLERGY_CLASS_MAP: Dict[str, List[str]] = {
    "penicillin": ["penicillin", "amoxicillin", "ampicillin", "augmentin", "amoxiclav", "piperacillin", "cloxacillin", "amoxycillin"],
    "beta-lactam": ["penicillin", "amoxicillin", "ampicillin", "augmentin", "cephalexin", "cefixime", "ceftriaxone", "cefuroxime"],
    "amoxicillin": ["amoxicillin", "amoxycillin", "augmentin", "amoxiclav", "penicillin", "ampicillin"],
    "sulfa": ["sulfa", "sulfamethoxazole", "cotrimoxazole", "trimethoprim-sulfamethoxazole", "sulfasalazine", "sulfadiazine", "furosemide", "celecoxib"],
    "sulfonamide": ["sulfa", "sulfamethoxazole", "cotrimoxazole", "sulfasalazine", "furosemide", "celecoxib"],
    "nsaid": ["ibuprofen", "diclofenac", "naproxen", "aspirin", "aceclofenac", "ketorolac", "piroxicam", "mefenamic", "etoricoxib"],
    "aspirin": ["aspirin", "acetylsalicylic", "ibuprofen", "diclofenac", "naproxen"],
    "ibuprofen": ["ibuprofen", "diclofenac", "naproxen", "aspirin", "ketorolac"],
    "macrolide": ["azithromycin", "erythromycin", "clarithromycin", "roxithromycin"],
    "azithromycin": ["azithromycin", "erythromycin", "clarithromycin"],
    "fluoroquinolone": ["ciprofloxacin", "levofloxacin", "ofloxacin", "moxifloxacin", "norfloxacin"],
    "ciprofloxacin": ["ciprofloxacin", "levofloxacin", "ofloxacin"],
    "statin": ["atorvastatin", "rosuvastatin", "simvastatin", "pravastatin"],
    "paracetamol": ["paracetamol", "acetaminophen", "crocin", "dolo"],
    "acetaminophen": ["paracetamol", "acetaminophen", "crocin", "dolo"],
    "cephalosporin": ["cefixime", "ceftriaxone", "cephalexin", "cefuroxime", "cefpodoxime", "cefotaxime"],
}

# ISMP Look-Alike Sound-Alike (LASA) groups + High-Alert Medications
LASA_GROUPS: List[Tuple[List[str], str]] = [
    (["amoxicillin", "azithromycin", "augmentin"], "LASA Antibiotic Alert: Confirm Penicillin (Amoxicillin/Augmentin) vs. Macrolide (Azithromycin)."),
    (["metformin", "metronidazole"], "LASA Alert: Metformin (Antidiabetic) vs. Metronidazole (Antimicrobial) — verify salt & strength carefully."),
    (["atorvastatin", "amitriptyline", "amlodipine"], "LASA Alert: Cardiovascular Statin/CCB vs. Tricyclic Antidepressant — double-check formulation."),
    (["prednisone", "prednisolone", "methylprednisolone"], "LASA Corticosteroid Alert: Verify exact steroid salt and mg strength."),
    (["glipizide", "glyburide", "glimepiride"], "LASA Sulfonylurea High-Alert: Verify exact hypoglycemia-inducing agent & dose."),
    (["ceftriaxone", "cefotaxime", "cefixime"], "LASA Cephalosporin Alert: Verify exact parenteral/oral formulation."),
    (["losartan", "lorazepam", "loperamide"], "LASA Alert: Antihypertensive (Losartan) vs. Benzodiazepine (Lorazepam) vs. Antidiarrheal."),
    (["hydralazine", "hydroxyzine"], "LASA Alert: Vasodilator (Hydralazine) vs. Antihistamine (Hydroxyzine)."),
]

HIGH_ALERT_DRUGS: Dict[str, str] = {
    "insulin": "ISMP High-Alert Medication (Insulin): Double-check units/mL concentration, syringe/pen strength, and 2–8°C cold-chain.",
    "warfarin": "ISMP High-Alert Anticoagulant (Warfarin): Verify tablet mg color/strength and recent INR counseling.",
    "heparin": "ISMP High-Alert Anticoagulant (Heparin): Verify unit concentration before dispensing.",
    "enoxaparin": "ISMP High-Alert LMWH (Enoxaparin): Confirm prefilled syringe strength (40mg/60mg) and cold storage.",
    "digoxin": "ISMP Narrow Therapeutic Index (Digoxin): Confirm mcg dose (0.125 mg vs 0.25 mg) carefully.",
    "lithium": "ISMP Narrow Therapeutic Index (Lithium): Confirm SR vs IR strength and hydration/NSAID warnings.",
    "methotrexate": "ISMP High-Alert Drug (Methotrexate): Confirm WEEKLY vs daily dosing schedule to prevent fatal overdose.",
}
