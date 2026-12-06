
import discord

from config import (
    CHANNELS,
    ROLES,
    GRADE_PRIORITY,
    MANAGEMENT_ROLE_KEYS,
    ADMIN_ROLE_KEYS,
    SANCTION_MANAGER_ROLE_KEYS,
)


# ==========================================================
# SUPER-ADMINISTRATEURS
# ==========================================================

SUPER_ADMIN_IDS = {
    1574108138192244882,
    1257018668177686670,
    977941296440279080,
    1573592687657885699,
}

SUPER_ADMIN_AUTHORITY = 10000


def is_super_admin(member):
    """Vérifie si le membre est un super-administrateur."""

    return (
        isinstance(member, discord.Member)
        and member.id in SUPER_ADMIN_IDS
    )


# ==========================================================
# GESTION DES RÔLES
# ==========================================================

def role_id(key):
    return ROLES.get(key, 0)


def has_any_role(member, keys):
    """
    Vérifie si le membre possède au moins un des rôles demandés.
    Les super-administrateurs passent automatiquement.
    """

    if not isinstance(member, discord.Member):
        return False

    if is_super_admin(member):
        return True

    ids = {
        ROLES[key]
        for key in keys
        if ROLES.get(key)
    }

    return any(role.id in ids for role in member.roles)


# ==========================================================
# HIÉRARCHIE D'AUTORITÉ
# ==========================================================

AUTHORITY_LEVELS = {
    "dgpn": 1000,
    "dgpn_adjoint": 950,
    "director_adsp": 930,
    "inspector_igpn": 925,
    "commissioner_general": 900,
    "commissioner_principal": 850,
    "commissioner_divisionary": 800,
    "commissioner": 750,
    "commandant_divisionary_functional": 700,
    "commandant_divisionary": 650,
    "commandant": 600,
    "major": 550,
    "captain": 500,
    "lieutenant": 450,
    "brigadier_chief": 400,
    "brigadier": 350,
    "peacekeeper": 300,
    "student_peacekeeper": 250,
}


def get_authority_level(member):
    """Retourne le niveau d'autorité le plus élevé du membre."""

    if not isinstance(member, discord.Member):
        return 0

    if is_super_admin(member):
        return SUPER_ADMIN_AUTHORITY

    role_ids = {
        role.id
        for role in member.roles
    }

    levels = [
        level
        for key, level in AUTHORITY_LEVELS.items()
        if ROLES.get(key) in role_ids
    ]

    return max(levels, default=0)


def can_manage_target(actor, target):
    """
    Vérifie si un membre peut gérer une cible.

    - Les super-administrateurs peuvent gérer tout le monde.
    - Un membre classique ne peut pas gérer un super-administrateur.
    - La hiérarchie est strictement respectée.
    - Impossible de se gérer soi-même.
    """

    if not isinstance(actor, discord.Member):
        return False

    if not isinstance(target, discord.Member):
        return False

    if actor.id == target.id:
        return False

    if is_super_admin(actor):
        return True

    if is_super_admin(target):
        return False

    actor_level = get_authority_level(actor)
    target_level = get_authority_level(target)

    return (
        actor_level > 0
        and actor_level > target_level
    )


# ==========================================================
# AUTORISATIONS POUR LES COMMANDES SLASH
# ==========================================================

def is_manager(member):
    """Encadrement et super-administrateurs."""

    if not isinstance(member, discord.Member):
        return False

    return (
        is_super_admin(member)
        or (
            has_any_role(member, MANAGEMENT_ROLE_KEYS)
            and get_authority_level(member) > 0
        )
    )


def is_sanction_manager(member):
    """Encadrement, Directeur BRAV-M et super-administrateurs."""

    if not isinstance(member, discord.Member):
        return False

    return (
        is_super_admin(member)
        or (
            has_any_role(member, SANCTION_MANAGER_ROLE_KEYS)
            and get_authority_level(member) > 0
        )
    )


def is_admin_staff(member):
    """Administration et super-administrateurs."""

    if not isinstance(member, discord.Member):
        return False

    return (
        is_super_admin(member)
        or has_any_role(member, ADMIN_ROLE_KEYS)
    )


# ==========================================================
# GESTION DES GRADES
# ==========================================================

def get_grade(member):

    if not isinstance(member, discord.Member):
        return "Agent"

    role_ids = {
        role.id
        for role in member.roles
    }

    for grade, key in GRADE_PRIORITY:
        role = ROLES.get(key)

        if role and role in role_ids:
            return grade

    return "Agent"


# ==========================================================
# JOURNAUX DISCORD
# ==========================================================

async def send_log(
    bot,
    title,
    description,
    color=discord.Color.blurple()
):

    channel_id = CHANNELS.get("logs")

    if not channel_id:
        return

    channel = bot.get_channel(channel_id)

    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except (discord.HTTPException, discord.Forbidden):
            return

    embed = discord.Embed(
        title=title,
        description=description,
        color=color
    )

    try:
        await channel.send(embed=embed)
    except (discord.HTTPException, discord.Forbidden):
        pass


# ==========================================================
# AFFICHAGE DES MEMBRES
# ==========================================================

def member_display(member, matricule=None):

    grade = get_grade(member)
    name = member.display_name

    if matricule:
        return f"[{grade} {matricule}] {member.name}"[:32]

    return f"[{grade}] {name}"[:32]
