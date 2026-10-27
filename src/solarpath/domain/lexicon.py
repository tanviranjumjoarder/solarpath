"""Field lexicon for the deterministic reader: which label each layout uses for each field.

This is the reader's own copy of the label table (layouts L1 standard, L2 form-box, L3 synonym).
It is a documented template dependence (RISK-05): a package with unseen wording will come back
Missing, never guessed. The prose templates for layout L4 are at the bottom.
"""
from __future__ import annotations

LABELS = {  # key: (L1 standard, L2 form-box, L3 synonym)
    "project_id": ("Installer project ID", "PROJECT NO.", "Job reference"),
    "customer_alias": ("Customer name", "CUSTOMER", "Account holder"),
    "account_alias": ("FPL account number", "ACCT NO.", "Utility account"),
    "service_address": ("Service address", "SVC ADDRESS", "Installation address"),
    "jurisdiction": ("Permitting jurisdiction", "JURISDICTION (AHJ)", "Authority having jurisdiction"),
    "utility": ("Electric utility", "UTILITY", "Serving utility"),
    "program": ("Program", "PROGRAM", "Application type"),
    "system_type": ("Generation type", "SYSTEM TYPE", "Technology"),
    "storage": ("Battery storage", "STORAGE", "Energy storage"),
    "service_amps": ("Service ampacity", "SVC AMPS", "Main service size"),
    "service_voltage": ("Service voltage", "SVC VOLTS", "Voltage / phase"),
    "annual_consumption_kwh": ("Annual consumption (last 12 months)", "12-MO USAGE", "Historic annual usage"),
    "est_annual_production_kwh": ("Estimated annual production", "EST. PRODUCTION", "Modeled yearly output"),
    "preapproval_ref": ("FPL pre-approval reference", "PRE-APPROVAL REF", "Pre-approval number"),
    "preapproval_date": ("Pre-approval date", "PRE-APPROVAL DATE", "Pre-approved on"),
    "ia_signed_date": ("Interconnection agreement signed", "IA SIGNED", "Agreement executed by customer"),
    "permit_number": ("Building permit number", "PERMIT #", "Permit no."),
    "dc_kw_stated": ("System size (DC)", "DC SIZE", "Array rating"),
    "installer": ("Installer", "CONTRACTOR", "Installing contractor"),
    "module_make": ("Module manufacturer", "MODULE MFR", "PV panel brand"),
    "module_model": ("Module model", "MODULE MODEL", "Panel model no."),
    "module_w": ("Module rating (STC)", "MODULE W", "Panel wattage"),
    "module_count": ("Number of modules", "QTY MODULES", "Panel quantity"),
    "inverter_make": ("Inverter manufacturer", "INV MFR", "Inverter brand"),
    "inverter_model": ("Inverter model", "INV MODEL", "Inverter model no."),
    "inverter_type": ("Inverter type", "INV TYPE", "Conversion topology"),
    "inverter_ac_kw": ("Inverter AC rating (each)", "INV AC kW (EA)", "Rated AC output per unit"),
    "inverter_count": ("Number of inverters", "QTY INV", "Inverter quantity"),
    "inverter_ul1741": ("Inverter listing", "LISTING", "Certification statement"),
    "inverter_utility_interactive": ("Utility-interactive (anti-islanding)", "UTIL-INTERACTIVE", "Grid-interactive function"),
    "array_config": ("Array configuration", "ARRAY CONFIG", "String / branch layout"),
    "inverter_model_sld": ("Inverter model", "INV MODEL", "Inverter"),
    "ac_disconnect": ("AC disconnect", "AC DISC", "Disconnecting means"),
    "interconnection_point": ("Point of interconnection", "POI", "Interconnection method"),
    "building_department": ("Building department", "BLDG DEPT", "Issuing office"),
    "work_description": ("Description of work", "WORK DESC.", "Scope of work"),
    "permit_issue_date": ("Permit issued", "ISSUED", "Issue date"),
    "inspection_sts": ("STS – Solar attachment", "STS SOLAR ATTACH", "Solar attachment inspection"),
    "inspection_ele_rough": ("ELE – Electrical rough", "ELE ROUGH", "Electrical rough-in inspection"),
    "inspection_ele_final": ("ELE – Electrical final", "ELE FINAL", "Final electrical inspection"),
    "coordinator": ("Prepared by", "COORDINATOR", "Coordinator"),
    "next_owner": ("Next owner", "NEXT OWNER", "Hand off to"),
    "fpl_status": ("FPL application status", "FPL STATUS", "Utility submission status"),
    "checklist": ("Checklist", "CHECKLIST", "Items"),
    "notes": ("Notes", "NOTES", "Remarks"),
}

SLOT_FIELDS = {
    "APP": ["project_id", "customer_alias", "account_alias", "service_address", "jurisdiction", "utility",
            "program", "system_type", "storage", "service_amps", "service_voltage", "annual_consumption_kwh",
            "est_annual_production_kwh", "preapproval_ref", "preapproval_date", "ia_signed_date",
            "permit_number", "dc_kw_stated", "installer"],
    "EQS": ["project_id", "module_make", "module_model", "module_w", "module_count", "dc_kw_stated",
            "inverter_make", "inverter_model", "inverter_type", "inverter_ac_kw", "inverter_count",
            "inverter_ul1741", "inverter_utility_interactive"],
    "SLD": ["project_id", "service_address", "module_model", "module_count", "array_config", "dc_kw_stated",
            "inverter_model", "ac_disconnect", "interconnection_point"],
    "PMT": ["permit_number", "building_department", "service_address", "work_description", "installer",
            "permit_issue_date", "inspection_sts_status", "inspection_sts_date", "inspection_ele_rough_status",
            "inspection_ele_rough_date", "inspection_ele_final_status", "inspection_ele_final_date"],
    "HND": ["project_id", "account_alias", "coordinator", "next_owner", "fpl_status", "checklist", "notes"],
}


LAYOUT_INDEX = {"L1": 0, "L2": 1, "L3": 2}
INSPECTIONS = ("inspection_sts", "inspection_ele_rough", "inspection_ele_final")

# Prose templates (layout L4). {name} captures a field; {~word} is a spelled-out number to ignore.
PROSE = {
    "APP": [
        "This summary covers installer job {project_id} for {customer_alias}, FPL account {account_alias}, "
        "at {service_address}. The property is within {jurisdiction} and is served by {utility}.",
        "Program requested: {program}. Generation type: {system_type}; battery storage: {storage}. "
        "Electric service is {service_amps} at {service_voltage}.",
        "Over the last twelve months the home used {annual_consumption_kwh}; the modeled production of the new array is "
        "{est_annual_production_kwh} per year.",
        "FPL pre-approval {preapproval_ref} was issued on {preapproval_date}, and the customer signed the "
        "interconnection agreement on {ia_signed_date}. Building permit {permit_number} covers the work.",
        "The array is rated {dc_kw_stated}. Installer: {installer}.",
    ],
    "EQS": [
        "Job {project_id}. The array uses {~words} ({module_count}) {module_make} modules, model "
        "{module_model}, each rated {module_w} at standard test conditions, for a stated array size of {dc_kw_stated}.",
        "Conversion: {inverter_count} x {inverter_make} {inverter_model} ({inverter_type}), rated {inverter_ac_kw} each.",
        "Listing statement: {inverter_ul1741}. Utility-interactive function: {inverter_utility_interactive}.",
    ],
    "SLD": [
        "Job {project_id} at {service_address}. Array: {module_count} modules of model {module_model}, "
        "arranged as {array_config}; stated size {dc_kw_stated}.",
        "Inverter: {inverter_model}. {ac_disconnect}. Point of interconnection: {interconnection_point}.",
    ],
    "PMT": [
        "Permit {permit_number} was issued by the {building_department} on {permit_issue_date} to "
        "{installer} for work at {service_address}.",
        "Description of work: {work_description}. Inspection history: STS solar attachment {inspection_sts_status} on "
        "{inspection_sts_date}; ELE electrical rough {inspection_ele_rough_status} on {inspection_ele_rough_date}; "
        "ELE electrical final {inspection_ele_final_status} on {inspection_ele_final_date}.",
    ],
    "HND": [
        "Handoff for job {project_id} (FPL account {account_alias}), prepared by {coordinator}. "
        "Next owner: {next_owner}. FPL application status: {fpl_status}.",
    ],
}
