
# ==========================================================
# POLICE NATIONALE BOT — CONFIGURATION
# ==========================================================

GUILD_ID = 1574475227021447280


# ==========================================================
# SALONS DISCORD
# ==========================================================

CHANNELS = {
    "commands": 1575920897426985130,
    "matricules": 1574475228535328871,
    "logs": 1575157145333137509,
    "sanctions": 1575156557665144893,
    "reports": 1575921548659916962,
    "suggestions": 1574475228849897544,
    "announcements": 1574475228296511607,
    "mandates": 1575930342496538724,
    "agent_profiles": 1576644881407934676,
}


# ==========================================================
# RÔLES DISCORD
# ==========================================================

ROLES = {
    # IGPN
    "igpn_category": 1575549613987856474,
    "inspector_igpn": 1575549700759748670,

    # Direction générale
    "dg_category": 1575548648819794063,
    "dgpn": 1575548648819794063,
    "dgpn_adjoint": 1575548958074478673,

    # Négociation
    "negotiation_category": 1575549140480426046,
    "dgng": 1575549249926725714,
    "dang": 1575549349398716638,
    "negotiator": 1575549415031316591,
    "negotiator_trainee": 1575549469393559682,

    # Commissaires
    "commissioners_category": 1575548081561276438,
    "commissioner_general": 1575548382246740028,
    "commissioner_principal": 1575548283970125854,
    "commissioner_divisionary": 1575548331973935174,
    "commissioner": 1575548217871831070,

    # Officiers
    "officers_category": 1575549059660251146,
    "commandant_divisionary_functional": 1575549505246601286,
    "commandant_divisionary": 1575549463156625549,
    "commandant": 1575549363357224970,
    "major": 1575549243522023424,
    "lieutenant": 1575549323435974789,
    "captain": 1575549364581966135,
    "brigadier_chief": 1575548658223681556,
    "brigadier": 1575548580922523729,

    # Gardiens de la paix
    "peacekeeper_category": 1575547914439360522,
    "peacekeeper": 1575548489897877565,
    "student_peacekeeper": 1575548194581127188,

    # Unités
    "units_category": 1575553099790155990,
    "bmu": 1575553175966982154,
    "bac": 1575553452002512956,
    "raid": 1575553558881902643,

    # Qualifications
    "qualifications_category": 1575552521966194728,
    "glock26": 1575552609065107556,
    "mp5": 1575552749985071337,
    "g36": 1575552784198013009,
    "barriers": 1575552864183386204,
    "radar": 1575552950414213313,

    # Rôles généraux
    "police_nationale": 1575558689769914378,
    "civils": 1575553891599253586,

    # Sanctions
    "blacklist": 1575789922776911884,
    "warn1": 1575790033838022786,
    "warn2": 1575790090167390248,
    "warn3": 1575790142172561538,
    "suspension": 1575790301233029200,
    "absence": 1575922528998793379,
    "gendarmerie": 1575909743900369107,

    # Direction et unités
    "director_adsp": 1576572647427416184,
    "bravm": 1576506528427413545,
    "director_bravm": 1577651287795965968,

    # Compatibilité serveur
    "awaiting_oral": 1576642779654787385,
    "in_training": 1576641508746993815,
}


# ==========================================================
# HIÉRARCHIE DES GRADES
# ==========================================================

GRADE_PRIORITY = [
    ("Directeur Général de la Police Nationale", "dgpn"),
    ("Directeur Général Adjoint", "dgpn_adjoint"),
    ("Directeur de l'ADSP", "director_adsp"),
    ("Commissaire Général", "commissioner_general"),
    ("Commissaire Principal", "commissioner_principal"),
    ("Commissaire Divisionnaire", "commissioner_divisionary"),
    ("Commissaire de Police", "commissioner"),
    ("Commandant Divisionnaire Fonctionnel", "commandant_divisionary_functional"),
    ("Commandant Divisionnaire", "commandant_divisionary"),
    ("Commandant de Police", "commandant"),
    ("Capitaine de Police", "captain"),
    ("Lieutenant de Police", "lieutenant"),
    ("Major de Police", "major"),
    ("Brigadier-Chef de Police", "brigadier_chief"),
    ("Brigadier de Police", "brigadier"),
    ("Gardien de la Paix", "peacekeeper"),
    ("Élève Gardien de la Paix", "student_peacekeeper"),
]


# ==========================================================
# AUTORISATIONS
# ==========================================================

# Encadrement général
MANAGEMENT_ROLE_KEYS = [
    "dgpn",
    "dgpn_adjoint",
    "inspector_igpn",
    "commissioner_general",
    "commissioner_principal",
    "commissioner_divisionary",
    "commissioner",
]

# Validation des mandats
MANDATE_APPROVER_ROLE_KEYS = MANAGEMENT_ROLE_KEYS.copy()

# Gestion des sanctions
SANCTION_MANAGER_ROLE_KEYS = MANAGEMENT_ROLE_KEYS + [
    "director_bravm",
]

# Administration du bot
ADMIN_ROLE_KEYS = [
    "dgpn",
    "dgpn_adjoint",
    "inspector_igpn",
]

# Gestion des fiches agents
PROFILE_MANAGER_ROLE_IDS = []
