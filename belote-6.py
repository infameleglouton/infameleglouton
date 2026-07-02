#!/usr/bin/env python3
"""
Belote Coinchée - Jeu complet en Python avec IA
Équipe 0 (Humain + Bot2) vs Équipe 1 (Bot1 + Bot3)
Positions : 0=Sud(Humain), 1=Ouest(Bot), 2=Nord(Bot), 3=Est(Bot)
"""

import pygame
import sys
import random
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional

# ─────────────────────────────────────────────
#  CONSTANTES
# ─────────────────────────────────────────────
W, H = 1100, 780
FPS  = 60

SUITS   = ['♠', '♥', '♦', '♣']
RANKS   = ['7', '8', '9', '10', 'J', 'Q', 'K', 'A']

# Valeurs en points hors atout
POINTS_NORMAL  = {'7':0,'8':0,'9':0,'J':2,'Q':3,'K':4,'10':10,'A':11}
# Valeurs à l'atout
POINTS_TRUMP   = {'7':0,'8':0,'9':14,'J':20,'Q':3,'K':4,'10':10,'A':11}
# Ordre de force hors atout
ORDER_NORMAL   = ['7','8','9','J','Q','K','10','A']
# Ordre de force atout
ORDER_TRUMP    = ['7','8','Q','K','10','A','9','J']

PLAYER_NAMES = ['Vous (Sud)', 'Ouest (IA)', 'Nord (IA)', 'Est (IA)']
TEAM_NAMES   = ['Équipe NS', 'Équipe EO']

# Couleurs palette
BG       = (0, 100, 40)      # vert tapis
BG2      = (0, 80, 30)
WHITE    = (255, 255, 255)
BLACK    = (0, 0, 0)
GOLD     = (220, 180, 50)
RED_C    = (200, 40, 40)
BLUE_C   = (40, 80, 200)
GRAY     = (160, 160, 160)
DARK     = (20, 20, 20)
CREAM    = (245, 235, 200)
GREEN_H  = (50, 200, 80)
ORANGE   = (220, 120, 20)
PURPLE   = (140, 60, 180)
SHADOW   = (0, 0, 0, 120)

SUIT_COLOR = {'♠': DARK, '♣': DARK, '♥': RED_C, '♦': RED_C}

# ─────────────────────────────────────────────
#  CARTE
# ─────────────────────────────────────────────
@dataclass
class Card:
    rank: str
    suit: str

    def __repr__(self):
        return f"{self.rank}{self.suit}"

    def __eq__(self, other):
        return isinstance(other, Card) and self.rank == other.rank and self.suit == other.suit

    def __hash__(self):
        return hash((self.rank, self.suit))

    def points(self, trump: str) -> int:
        if self.suit == trump:
            return POINTS_TRUMP[self.rank]
        return POINTS_NORMAL[self.rank]

    def strength(self, trump: str, led_suit: str) -> int:
        """Force relative pour comparer les cartes dans un pli"""
        if self.suit == trump:
            return 100 + ORDER_TRUMP.index(self.rank)
        if self.suit == led_suit:
            return ORDER_NORMAL.index(self.rank)
        return -1


def make_deck() -> list[Card]:
    deck = [Card(r, s) for s in SUITS for r in RANKS]
    random.shuffle(deck)
    return deck


# ─────────────────────────────────────────────
#  IA – LOGIQUE DE JEU
# ─────────────────────────────────────────────
class AIPlayer:
    """
    IA belote — niveau intermédiaire+
    Améliorations v2 :
      - Mémoire des cartes jouées  → sait quelles cartes sont encore en jeu
      - Conscience du contrat      → change de stratégie si la donne est en danger
      - Entame intelligente        → tire les atouts si preneur, sinon couleur sûre
      - Défausse optimisée         → garde les cartes utiles selon l'état de la partie
    """

    # ── LÉGALITÉ ────────────────────────────────────────────────
    @staticmethod
    def legal_cards(hand, trick, trump, leader, player_id):
        if not trick:
            return hand[:]
        led_suit = trick[0][1].suit
        same_suit = [c for c in hand if c.suit == led_suit]
        trumps_in_hand = [c for c in hand if c.suit == trump]
        current_winner_card = AIPlayer._trick_winner_card(trick, trump)
        current_winner_pid  = trick[[c for _,c in trick].index(current_winner_card)][0] if current_winner_card else None
        partner = (player_id + 2) % 4
        partner_winning = (current_winner_pid == partner)

        if led_suit == trump:
            if same_suit:
                higher = [c for c in same_suit
                          if c.strength(trump, trump) > (current_winner_card.strength(trump, trump) if current_winner_card else -1)]
                return higher if higher else same_suit
            elif trumps_in_hand:
                return trumps_in_hand
            else:
                return hand[:]
        else:
            if same_suit:
                return same_suit
            if trumps_in_hand and not partner_winning:
                trump_on_table = [c for _,c in trick if c.suit == trump]
                if trump_on_table:
                    best_on_table = max(trump_on_table, key=lambda c: ORDER_TRUMP.index(c.rank))
                    higher = [c for c in trumps_in_hand
                              if ORDER_TRUMP.index(c.rank) > ORDER_TRUMP.index(best_on_table.rank)]
                    return higher if higher else trumps_in_hand
                else:
                    return trumps_in_hand
            non_trump = [c for c in hand if c.suit != trump]
            return non_trump if non_trump else hand[:]

    @staticmethod
    def _trick_winner_card(trick, trump):
        if not trick:
            return None
        led_suit = trick[0][1].suit
        return max((c for _,c in trick), key=lambda c: c.strength(trump, led_suit))

    # ── POINT D'ENTRÉE PRINCIPAL ─────────────────────────────────
    @staticmethod
    def choose_card(hand, trick, trump, leader, player_id,
                    scores, tricks_won,
                    played_cards=None, taker=-1, round_scores=None,
                    known_voids=None) -> Card:
        """
        played_cards : set[Card] des cartes déjà jouées ce tour
        taker        : joueur qui a pris l'atout (-1 si inconnu)
        round_scores : [pts_NS, pts_EO] en cours
        known_voids  : {player_id: set(couleurs)} — couleurs dont on sait qu'un joueur n'a plus
        """
        if played_cards is None:
            played_cards = set()
        if round_scores is None:
            round_scores = [0, 0]
        if known_voids is None:
            known_voids = {0: set(), 1: set(), 2: set(), 3: set()}

        legal = AIPlayer.legal_cards(hand, trick, trump, leader, player_id)

        # Contexte du contrat
        taker_team   = 0 if taker in (0, 2) else 1
        my_team      = 0 if player_id in (0, 2) else 1
        i_am_taker_team = (my_team == taker_team)
        pts_taker    = round_scores[taker_team]
        pts_def      = round_scores[1 - taker_team]
        contract_in_danger = i_am_taker_team and pts_taker <= pts_def  # on est en train de chuter

        # Cartes encore en jeu (non jouées, pas sur le pli courant, pas dans ma main)
        all_cards = set(Card(r, s) for s in SUITS for r in RANKS)
        current_trick_cards = {c for _, c in trick}
        remaining = all_cards - played_cards - current_trick_cards - set(hand)

        # Nombre d'atouts encore détenus par les adversaires (info clé pour savoir
        # s'il reste utile de "tirer l'atout").
        trumps_seen = {c for c in played_cards if c.suit == trump} | {c for c in hand if c.suit == trump} \
                      | {c for _, c in trick if c.suit == trump}
        opp_trumps_remaining = 8 - len(trumps_seen)

        if not trick:
            return AIPlayer._lead_strategy(
                hand, legal, trump, player_id,
                remaining, contract_in_danger, i_am_taker_team, taker,
                known_voids, opp_trumps_remaining
            )
        return AIPlayer._follow_strategy(
            hand, legal, trick, trump, player_id,
            remaining, contract_in_danger, i_am_taker_team, known_voids
        )

    # ── ENTAME ───────────────────────────────────────────────────
    @staticmethod
    def _lead_strategy(hand, legal, trump, player_id,
                       remaining, contract_in_danger, i_am_taker_team, taker,
                       known_voids, opp_trumps_remaining):
        """
        Logique d'entame enrichie :
        - Si on est preneur → tirer l'atout tant que l'adversaire en a, puis cash les maîtresses
        - Défense → exploiter les vides connues pour affaiblir le camp du preneur
        - Sinon entamer par une couleur sûre (As maître, couleur sans atout adverse)
        """
        trumps = sorted([c for c in legal if c.suit == trump],
                        key=lambda c: ORDER_TRUMP.index(c.rank), reverse=True)
        non_trumps = [c for c in legal if c.suit != trump]
        my_trumps = [c for c in hand if c.suit == trump]
        partner = (player_id + 2) % 4
        next_player = (player_id + 1) % 4  # premier joueur à répondre à notre entame

        # Preneur / partenaire du preneur : tirer les atouts tant que l'adversaire en a.
        if i_am_taker_team and trumps and opp_trumps_remaining > 0:
            top_trump = trumps[0]
            strong_control = top_trump.rank in ('J', '9') or len(my_trumps) >= 4
            if contract_in_danger or strong_control:
                return top_trump

        # Jouer d'abord les cartes devenues maîtresses dans leur couleur.
        master_non_trumps = [c for c in non_trumps
                             if AIPlayer._is_master_with_remaining(c, trump, remaining)]
        if master_non_trumps:
            # Parmi les maîtresses, éviter si possible celle qu'un adversaire void pourrait couper.
            safe_masters = [c for c in master_non_trumps
                            if not (next_player != partner and c.suit in known_voids.get(next_player, set()))]
            pool = safe_masters if safe_masters else master_non_trumps
            return max(pool, key=lambda c: (c.points(trump), ORDER_NORMAL.index(c.rank)))

        # Défense : si le PRENEUR est connu comme void dans une couleur qu'on détient
        # sans grande valeur, l'y forcer pour lui faire brûler un atout.
        if not i_am_taker_team and taker >= 0 and taker != player_id and taker != partner:
            bleed_candidates = [c for c in non_trumps
                                if c.suit in known_voids.get(taker, set()) and c.points(trump) == 0]
            if bleed_candidates and my_trumps:  # utile seulement si ça sert à user ses atouts
                return min(bleed_candidates, key=lambda c: ORDER_NORMAL.index(c.rank))

        # Les As restent de bonnes entames, surtout dans une couleur longue —
        # sauf si le joueur suivant (non partenaire) est void dans cette couleur (il coupe direct).
        aces = [c for c in non_trumps if c.rank == 'A']
        if aces:
            safe_aces = [c for c in aces
                        if not (next_player != partner and c.suit in known_voids.get(next_player, set()))]
            pool = safe_aces if safe_aces else aces
            return max(pool, key=lambda c: (len([x for x in hand if x.suit == c.suit]), c.points(trump)))

        # Le 10 devient très bon si l'As de la couleur est déjà tombé ou dans notre main.
        promoted_tens = [c for c in non_trumps
                         if c.rank == '10' and not any(x.suit == c.suit and x.rank == 'A' for x in remaining)]
        if promoted_tens:
            return max(promoted_tens, key=lambda c: c.points(trump))

        # Défense : chercher les coupes futures avec les singletons hors atout.
        if not i_am_taker_team:
            by_suit = {}
            for c in non_trumps:
                by_suit.setdefault(c.suit, []).append(c)
            singletons = [cards[0] for cards in by_suit.values() if len(cards) == 1]
            if singletons:
                return min(singletons, key=lambda c: (c.points(trump), ORDER_NORMAL.index(c.rank)))

        # Sinon, préserver les points et les atouts forts.
        low = sorted([c for c in legal if c.points(trump) == 0],
                     key=lambda c: ORDER_NORMAL.index(c.rank) if c.suit != trump
                                   else ORDER_TRUMP.index(c.rank))
        if low:
            return low[0]

        return min(legal,
                   key=lambda c: (c.points(trump),
                                  ORDER_TRUMP.index(c.rank) if c.suit == trump else ORDER_NORMAL.index(c.rank)))

    # ── SUIVI ────────────────────────────────────────────────────
    @staticmethod
    def _follow_strategy(hand, legal, trick, trump, player_id,
                         remaining, contract_in_danger, i_am_taker_team, known_voids):
        led_suit = trick[0][1].suit
        winner_card = AIPlayer._trick_winner_card(trick, trump)
        winner_pid  = trick[[c for _,c in trick].index(winner_card)][0]
        partner     = (player_id + 2) % 4
        partner_winning = (winner_pid == partner)
        trick_value = sum(c.points(trump) for _, c in trick)

        same_suit_legal = [c for c in legal if c.suit == led_suit]
        trump_legal     = [c for c in legal if c.suit == trump]

        # ────────────────────────────────────────────
        #  A. Partenaire maître du pli
        # ────────────────────────────────────────────
        if partner_winning:
            # Vérifier si le partenaire EST vraiment maître (personne ne peut surpasser)
            partner_card = winner_card
            can_be_beaten = AIPlayer._can_be_beaten(
                partner_card, trick, trump, remaining, player_id, known_voids)

            if not can_be_beaten:
                # Partenaire gagne à coup sûr → déposer des points
                valuable = [c for c in legal if c.points(trump) >= 10 and c.suit != trump]
                if valuable:
                    return max(valuable, key=lambda c: c.points(trump))
                # Sinon petite carte pour garder les bonnes
                return min(legal, key=lambda c: c.points(trump))
            else:
                # Partenaire risque d'être battu → ne pas gaspiller de points
                return min(legal, key=lambda c: c.points(trump))

        # ────────────────────────────────────────────
        #  B. Adversaire maître — on suit la couleur
        # ────────────────────────────────────────────
        if same_suit_legal:
            winning_same = [c for c in same_suit_legal
                            if c.strength(trump, led_suit) > winner_card.strength(trump, led_suit)]

            if winning_same:
                # Vaut-il la peine de monter ?
                # Oui si : pli précieux, ou contrat en danger, ou on est dernier à jouer
                last_to_play = (len(trick) == 3)
                if trick_value >= 5 or contract_in_danger or last_to_play:
                    # Monter avec le minimum suffisant (pas gaspiller un As si un Roi suffit)
                    min_winning = min(winning_same, key=lambda c: c.strength(trump, led_suit))
                    return min_winning
                else:
                    # Pli sans valeur → petite carte
                    return min(same_suit_legal, key=lambda c: AIPlayer._card_order(c, trump))
            else:
                # On ne peut pas prendre → petite carte pour garder les grosses
                return min(same_suit_legal, key=lambda c: AIPlayer._card_order(c, trump))

        # ────────────────────────────────────────────
        #  C. Adversaire maître — on n'a pas la couleur
        # ────────────────────────────────────────────
        if trump_legal:
            # Couper seulement si le pli vaut le coup ou contrat en danger
            if trick_value >= 4 or contract_in_danger:
                best_trump_on_table = None
                table_trumps = [c for _,c in trick if c.suit == trump]
                if table_trumps:
                    best_trump_on_table = max(table_trumps, key=lambda c: ORDER_TRUMP.index(c.rank))

                if best_trump_on_table:
                    # Monter sur l'atout adverse avec le plus petit suffisant
                    higher = [c for c in trump_legal
                              if ORDER_TRUMP.index(c.rank) > ORDER_TRUMP.index(best_trump_on_table.rank)]
                    if higher:
                        return min(higher, key=lambda c: ORDER_TRUMP.index(c.rank))
                    # On ne peut pas monter → pisser avec le plus petit
                    return min(trump_legal, key=lambda c: ORDER_TRUMP.index(c.rank))
                else:
                    # Pas encore d'atout en jeu → couper avec le plus petit
                    return min(trump_legal, key=lambda c: ORDER_TRUMP.index(c.rank))

        # ────────────────────────────────────────────
        #  D. Défausse — ni couleur ni atout utile
        # ────────────────────────────────────────────
        # Garder les atouts et les cartes maîtresses → défausser le reste
        # Priorité : défausser une carte dont la couleur a un As encore en jeu (non maître)
        non_trump_legal = [c for c in legal if c.suit != trump]
        if non_trump_legal:
            # Écarter la couleur la moins prometteuse
            def discard_score(c):
                suit_remaining = [x for x in remaining if x.suit == c.suit]
                has_ace_remaining = any(x.rank == 'A' for x in suit_remaining)
                pts = c.points(trump)
                # Pénaliser les couleurs où l'As adverse est encore en jeu
                danger = 10 if has_ace_remaining else 0
                return pts + danger  # on veut défausser celle avec le score le plus bas

            return min(non_trump_legal, key=discard_score)

        return min(legal, key=lambda c: c.points(trump))

    # ── UTILITAIRES ──────────────────────────────────────────────
    @staticmethod
    def _card_order(card, trump):
        """Ordre croissant dans une couleur, avec l'ordre spécial de l'atout."""
        if card.suit == trump:
            return ORDER_TRUMP.index(card.rank)
        return ORDER_NORMAL.index(card.rank)

    @staticmethod
    def _is_master_with_remaining(card, trump, remaining):
        """Vérifie si aucune carte encore inconnue ne dépasse cette carte dans sa couleur."""
        order = ORDER_TRUMP if card.suit == trump else ORDER_NORMAL
        idx = order.index(card.rank)
        return not any(c.suit == card.suit and order.index(c.rank) > idx for c in remaining)

    @staticmethod
    def _can_be_beaten(card, trick, trump, remaining, player_id, known_voids=None):
        """Vérifie si un adversaire qui doit encore jouer peut réellement battre la carte gagnante."""
        if known_voids is None:
            known_voids = {}
        future_opponents = AIPlayer._future_opponents(trick, player_id)
        if not future_opponents:
            return False

        led_suit = trick[0][1].suit
        card_strength = card.strength(trump, led_suit)
        for c in remaining:
            if c.strength(trump, led_suit) > card_strength:
                # Cette carte ne menace réellement le pli que si au moins un des
                # adversaires restants peut encore la détenir (pas connu void dans sa couleur).
                if any(c.suit not in known_voids.get(op, set()) for op in future_opponents):
                    return True
        return False

    @staticmethod
    def _future_opponents(trick, player_id):
        """Joueurs adverses qui parleront encore après le joueur courant."""
        leader = trick[0][0]
        already_played = len(trick)
        players_after_me = [(leader + i) % 4 for i in range(already_played + 1, 4)]
        partner = (player_id + 2) % 4
        return [p for p in players_after_me if p not in (player_id, partner)]

    @staticmethod
    def _is_master(card, trump, played_cards, hand):
        """Vérifie si une carte est maîtresse (aucune carte plus haute possible)."""
        remaining_all = set(Card(r, s) for s in SUITS for r in RANKS) - played_cards - set(hand)
        if card.suit == trump:
            idx = ORDER_TRUMP.index(card.rank)
            return not any(c.suit == trump and ORDER_TRUMP.index(c.rank) > idx
                           for c in remaining_all)
        else:
            idx = ORDER_NORMAL.index(card.rank)
            return not any(c.suit == card.suit and ORDER_NORMAL.index(c.rank) > idx
                           for c in remaining_all)

    # ── ENCHÈRES ─────────────────────────────────────────────────
    @staticmethod
    def choose_trump_round1(hand, turned_card, player_id, dealer):
        # Si un joueur prend, il reçoit la carte retournée : elle compte donc dans son évaluation.
        eval_hand = hand[:] + [turned_card]
        score = AIPlayer._evaluate_trump(eval_hand, turned_card.suit)
        threshold = 28 if player_id == dealer else 31
        return turned_card.suit if score >= threshold else None

    @staticmethod
    def choose_trump_round2(hand, excluded_suit, turned_card=None, player_id=-1, dealer=-1):
        # Au tour 2, la carte retournée ne revient à personne : on évalue la main telle quelle.
        best_suit, best_score = None, 0
        for suit in SUITS:
            if suit == excluded_suit:
                continue
            score = AIPlayer._evaluate_trump(hand, suit)
            if score > best_score:
                best_score, best_suit = score, suit
        threshold = 24 if player_id == dealer else 26
        return best_suit if best_score >= threshold else None

    @staticmethod
    def choose_trump(hand):
        best_suit, best_score = None, 0
        for suit in SUITS:
            score = AIPlayer._evaluate_trump(hand, suit)
            if score > best_score:
                best_score, best_suit = score, suit
        return best_suit if best_score >= 35 else None

    @staticmethod
    def _evaluate_trump(hand, suit):
        score = 0
        trump_cards = [c for c in hand if c.suit == suit]
        other_cards = [c for c in hand if c.suit != suit]
        for c in trump_cards:
            score += {'J':25,'9':18,'A':12,'10':10,'K':7,'Q':5,'8':2,'7':1}[c.rank]
        n = len(trump_cards)
        score += [0, 0, 2, 6, 12, 20, 25][min(n, 6)]
        for c in other_cards:
            if c.rank == 'A':  score += 5
            if c.rank == '10': score += 3
        # Belote (Roi + Dame d'atout) : 20 points quasi garantis si on prend cette couleur.
        trump_ranks = {c.rank for c in trump_cards}
        if 'K' in trump_ranks and 'Q' in trump_ranks:
            score += 15
        return score


# ─────────────────────────────────────────────
#  ÉTAT DE LA PARTIE
# ─────────────────────────────────────────────
class Phase(Enum):
    DEALING     = 0
    BIDDING     = 1
    DISCARDING  = 5   # le preneur doit écarter une carte (après avoir récupéré la carte retournée)
    PLAYING     = 2
    END_ROUND   = 3
    GAME_OVER   = 4

@dataclass
class GameState:
    hands: list[list[Card]] = field(default_factory=lambda: [[] for _ in range(4)])
    undealt_cards: list[Card] = field(default_factory=list)
    trick: list[tuple[int,Card]] = field(default_factory=list)   # [(player_id, card), ...]
    trump: str = ''
    taker: int = -1          # joueur qui a pris
    leader: int = 0          # joueur qui entame ce pli
    current_player: int = 0
    phase: Phase = Phase.DEALING
    scores: list[int] = field(default_factory=lambda: [0, 0])    # équipe 0 (NS), équipe 1 (EO)
    round_scores: list[int] = field(default_factory=lambda: [0, 0])
    tricks_won: list[int] = field(default_factory=lambda: [0, 0])
    dealer: int = 2
    bid_turn: int = 0
    bid_passes: int = 0
    bid_round: int = 1          # 1 = premier tour (couleur imposée), 2 = second tour (libre)
    turned_card: Optional[Card] = None   # carte retournée lors du premier tour
    selected_card: Optional[Card] = None
    message: str = ''
    message_timer: float = 0
    last_trick: list[tuple[int,Card]] = field(default_factory=list)
    last_trick_winner: int = -1
    round_num: int = 0
    bot_delay: float = 0
    bid_history: list = field(default_factory=list)   # [(player, suit or None)]
    dix_de_der: bool = False  # bonus 10 pts
    played_cards: set = field(default_factory=set)    # cartes jouées ce tour (mémoire IA)
    known_voids: dict = field(default_factory=lambda: {0: set(), 1: set(), 2: set(), 3: set()})
    # ↑ known_voids[pid] = couleurs dont on est certain que le joueur pid n'a plus aucune carte
    belote_players: set = field(default_factory=set)  # joueurs possédant Roi + Dame d'atout
    belote_played: dict = field(default_factory=dict)  # cartes K/Q d'atout déjà jouées par joueur
    belote_scored: set = field(default_factory=set)    # joueurs dont la rebelote a déjà marqué
    belote_bonus: list[int] = field(default_factory=lambda: [0, 0])

    # Animation de la carte en train d'être jouée (glissement main -> centre)
    anim_card: Optional[Card] = None
    anim_player: int = -1
    anim_start_pos: tuple = (0, 0)
    anim_end_pos: tuple = (0, 0)
    anim_start_time: float = 0
    anim_duration: float = 0.28
    anim_pending_trick_complete: bool = False   # le pli est plein, en attente de fin d'anim avant résolution

    # Highlight de la dernière carte posée sur la table (halo doré qui s'estompe)
    last_played_card: Optional[Card] = None
    last_played_player: int = -1
    last_played_time: float = 0
    highlight_duration: float = 1.0

    # Pause après résolution d'un pli, pour laisser le temps de voir les 4 cartes
    trick_resolve_time: float = 0
    trick_pause_duration: float = 1.1
    pending_trick_resolution: bool = False


# ─────────────────────────────────────────────
#  RENDU DES CARTES (pygame)
# ─────────────────────────────────────────────
CARD_W, CARD_H = 72, 105

def draw_card(surface, card: Card, x, y, face_up=True, highlight=False, small=False):
    cw = CARD_W if not small else 48
    ch = CARD_H if not small else 70

    shadow = pygame.Surface((cw, ch), pygame.SRCALPHA)
    shadow.fill((0, 0, 0, 60))
    surface.blit(shadow, (x+4, y+4))

    rect = pygame.Rect(x, y, cw, ch)
    color = CREAM if face_up else (30, 80, 160)
    pygame.draw.rect(surface, color, rect, border_radius=7)
    pygame.draw.rect(surface, (180, 160, 120) if face_up else (20, 60, 140), rect, 2, border_radius=7)

    if highlight:
        hl = pygame.Surface((cw, ch), pygame.SRCALPHA)
        hl.fill((255, 255, 100, 80))
        surface.blit(hl, (x, y))
        pygame.draw.rect(surface, GOLD, rect, 3, border_radius=7)

    if face_up and card:
        sc = SUIT_COLOR[card.suit]
        font_r = pygame.font.SysFont('segoeuisymbol', 18 if not small else 13, bold=True)
        font_s = pygame.font.SysFont('segoeuisymbol', 22 if not small else 16)

        t_rank = font_r.render(card.rank, True, sc)
        t_suit = font_s.render(card.suit, True, sc)

        surface.blit(t_rank, (x+5, y+4))
        surface.blit(t_suit, (x+5, y+4+t_rank.get_height()))

        # Coin inférieur droit (inversé)
        tr2 = pygame.transform.rotate(t_rank, 180)
        ts2 = pygame.transform.rotate(t_suit, 180)
        surface.blit(ts2, (x+cw-t_suit.get_width()-5, y+ch-t_suit.get_height()-t_rank.get_height()-4))
        surface.blit(tr2, (x+cw-t_rank.get_width()-5, y+ch-t_rank.get_height()-4))

        # Symbole central
        font_big = pygame.font.SysFont('segoeuisymbol', 32 if not small else 22)
        t_big = font_big.render(card.suit, True, sc)
        surface.blit(t_big, (x + cw//2 - t_big.get_width()//2,
                              y + ch//2 - t_big.get_height()//2))
    elif not face_up:
        # Dos de carte avec motif
        font_b = pygame.font.SysFont('segoeuisymbol', 26 if not small else 18)
        t = font_b.render('🂠', True, (100, 140, 200))
        surface.blit(t, (x + cw//2 - t.get_width()//2, y + ch//2 - t.get_height()//2))


# ─────────────────────────────────────────────
#  JEU PRINCIPAL
# ─────────────────────────────────────────────
class BeloteGame:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption('Belote Coinchée')
        self.screen = pygame.display.set_mode((W, H))
        self.clock  = pygame.time.Clock()

        self.font_sm = pygame.font.SysFont('segoeui', 15)
        self.font_md = pygame.font.SysFont('segoeui', 18, bold=True)
        self.font_lg = pygame.font.SysFont('segoeui', 22, bold=True)
        self.font_xl = pygame.font.SysFont('segoeui', 30, bold=True)
        self.font_suit = pygame.font.SysFont('segoeuisymbol', 22)

        self.gs = GameState()
        self.start_new_round()

    # ── NOUVELLE DONNE ──────────────────────────────────────────
    def start_new_round(self):
        gs = self.gs
        gs.round_num += 1
        gs.dealer     = (gs.dealer + 1) % 4
        gs.trick      = []
        gs.trump      = ''
        gs.taker      = -1
        gs.round_scores = [0, 0]
        gs.tricks_won   = [0, 0]
        gs.last_trick   = []
        gs.last_trick_winner = -1
        gs.bid_passes = 0
        gs.bid_round  = 1
        gs.bid_turn   = (gs.dealer + 1) % 4
        gs.bid_history = []
        gs.dix_de_der  = False
        gs.played_cards = set()
        gs.known_voids = {0: set(), 1: set(), 2: set(), 3: set()}
        gs.belote_players = set()
        gs.belote_played = {}
        gs.belote_scored = set()
        gs.belote_bonus = [0, 0]
        gs.undealt_cards = []
        gs.selected_card = None
        gs.message = ''
        gs.leader = (gs.dealer + 1) % 4
        gs.anim_card = None
        gs.anim_player = -1
        gs.anim_pending_trick_complete = False
        gs.pending_trick_resolution = False
        gs.last_played_card = None
        gs.last_played_player = -1

        deck = make_deck()
        gs.hands = [deck[i*5:(i+1)*5] for i in range(4)]
        # Carte retournée visible pendant les enchères ; elle ira au donneur si l'atout est pris.
        gs.turned_card = deck[20]
        gs.undealt_cards = deck[21:]
        gs.phase = Phase.BIDDING
        gs.current_player = gs.bid_turn
        gs.bot_delay = time.time() + 0.8

    # ── BOUCLE PRINCIPALE ───────────────────────────────────────
    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000
            self.handle_events()
            self.update()
            self.draw()
            pygame.display.flip()

    def handle_events(self):
        gs = self.gs
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit(); sys.exit()
                if event.key == pygame.K_r and gs.phase in (Phase.GAME_OVER,):
                    self.gs = GameState()
                    self.start_new_round()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_click(event.pos)

    def handle_click(self, pos):
        gs = self.gs

        if gs.phase == Phase.GAME_OVER:
            # Nouvelle partie
            if self._in_rect(pos, W//2-100, H//2+80, 200, 50):
                self.gs = GameState()
                self.start_new_round()
            return

        if gs.phase == Phase.END_ROUND:
            if self._end_round_button_rect().collidepoint(pos):
                self.start_new_round()
            return

        if gs.phase == Phase.BIDDING and gs.current_player == 0:
            self._handle_bid_click(pos)
            return

        if gs.phase == Phase.DISCARDING and gs.current_player == 0:
            self._handle_discard_click(pos)
            return

        if gs.phase == Phase.PLAYING and gs.current_player == 0:
            self._handle_play_click(pos)

    def _handle_bid_click(self, pos):
        gs = self.gs
        if gs.bid_round == 1:
            take_rect = pygame.Rect(W//2 - 110, H//2 + 30, 100, 50)
            pass_rect = pygame.Rect(W//2 + 10,  H//2 + 30, 100, 50)
            if take_rect.collidepoint(pos):
                self._do_bid(0, gs.turned_card.suit)
            elif pass_rect.collidepoint(pos):
                self._do_bid(0, None)
        else:
            buttons = self._bid_buttons_round2()
            for key, rect in buttons.items():
                if rect.collidepoint(pos):
                    self._do_bid(0, None if key == 'PASS' else key)
                    return

    def _handle_discard_click(self, pos):
        gs = self.gs
        hand = gs.hands[0]
        legal = self._discard_legal(hand, gs.trump)
        positions = self._hand_positions(hand, 0)
        for card, (cx, cy) in reversed(positions):
            if pygame.Rect(cx, cy, CARD_W, CARD_H).collidepoint(pos):
                if card in legal:
                    self._do_discard(0, card)
                else:
                    gs.message = "Vous ne pouvez pas écarter un atout !"
                    gs.message_timer = time.time() + 2
                return

    def _handle_play_click(self, pos):
        gs = self.gs
        hand = gs.hands[0]
        positions = self._hand_positions(hand, 0)
        # On parcourt en sens inverse pour que les cartes du dessus (dernières dessinées) soient cliquées en priorité
        for card, (cx, cy) in reversed(positions):
            rect = pygame.Rect(cx, cy, CARD_W, CARD_H)
            if rect.collidepoint(pos):
                legal = AIPlayer.legal_cards(hand, gs.trick, gs.trump, gs.leader, 0)
                if card in legal:
                    gs.selected_card = card
                    self._play_card(0, card)
                else:
                    gs.message = "Cette carte n'est pas jouable !"
                    gs.message_timer = time.time() + 2
                return

    def _in_rect(self, pos, x, y, w, h):
        return pygame.Rect(x, y, w, h).collidepoint(pos)

    def _end_round_button_rect(self):
        panel_h = 440
        panel_y = H//2 - 210
        return pygame.Rect(W//2 - 100, panel_y + panel_h - 55, 200, 45)

    def _complete_deal_after_bid(self, taker: int):
        """Complète les mains à 8 cartes après une enchère acceptée."""
        gs = self.gs
        pool = gs.undealt_cards[:]

        if gs.bid_round == 1:
            # Tour 1 : le preneur reçoit la carte retournée dans sa main
            if gs.turned_card not in gs.hands[taker]:
                gs.hands[taker].append(gs.turned_card)
        else:
            # Tour 2 : la carte retournée n'a pas été prise, elle rejoint
            # le paquet à distribuer équitablement (elle ne va à personne en particulier)
            pool = pool + [gs.turned_card]

        order = [(gs.dealer + i) % 4 for i in range(1, 5)]
        for pid in order:
            need = 8 - len(gs.hands[pid])
            if need > 0:
                gs.hands[pid].extend(pool[:need])
                del pool[:need]
        gs.undealt_cards = []
        self._prepare_belote_rebelote()

    def _prepare_belote_rebelote(self):
        """Repère les joueurs qui possèdent Roi + Dame d'atout après la distribution."""
        gs = self.gs
        gs.belote_players = set()
        gs.belote_played = {}
        gs.belote_scored = set()
        gs.belote_bonus = [0, 0]
        if not gs.trump:
            return

        for pid, hand in enumerate(gs.hands):
            trump_ranks = {c.rank for c in hand if c.suit == gs.trump}
            if {'K', 'Q'} <= trump_ranks:
                gs.belote_players.add(pid)
                gs.belote_played[pid] = set()

    def _handle_belote_rebelote(self, player: int, card: Card):
        """Annonce Belote puis marque +20 quand la deuxième carte du couple est jouée."""
        gs = self.gs
        if player not in gs.belote_players:
            return
        if player in gs.belote_scored:
            return
        if card.suit != gs.trump or card.rank not in ('K', 'Q'):
            return

        played = gs.belote_played.setdefault(player, set())
        played.add(card.rank)
        player_name = PLAYER_NAMES[player].split('(')[0].strip()

        if {'K', 'Q'} <= played:
            team = 0 if player in (0, 2) else 1
            gs.belote_scored.add(player)
            gs.round_scores[team] += 20
            gs.belote_bonus[team] += 20
            gs.message = f"Rebelote pour {player_name} ! +20 pts"
        else:
            gs.message = f"Belote pour {player_name} !"
        gs.message_timer = time.time() + 2.2

    # ── MISE (ENCHÈRES) ─────────────────────────────────────────
    def _do_bid(self, player: int, suit: Optional[str]):
        gs = self.gs
        gs.bid_history.append((player, suit, gs.bid_round))

        if suit is not None:
            # Quelqu'un prend : on termine la distribution, puis le jeu commence.
            gs.trump = suit
            gs.taker = player
            gs.leader = (gs.dealer + 1) % 4
            self._complete_deal_after_bid(player)
            gs.phase = Phase.PLAYING
            gs.current_player = gs.leader
            gs.message = f"{PLAYER_NAMES[player].split('(')[0].strip()} prend {suit}"
            gs.message_timer = time.time() + 1.8
            if gs.current_player != 0:
                gs.bot_delay = time.time() + 0.8
        else:
            # Passe
            gs.bid_passes += 1
            next_player = (player + 1) % 4

            if gs.bid_round == 1 and gs.bid_passes >= 4:
                # Tout le monde a passé au tour 1 → on passe au tour 2
                gs.bid_round  = 2
                gs.bid_passes = 0
                gs.bid_turn   = (gs.dealer + 1) % 4
                gs.current_player = gs.bid_turn
                gs.bot_delay = time.time() + 0.8
            elif gs.bid_round == 2 and gs.bid_passes >= 4:
                # Tout le monde passe au tour 2 → redistribuer
                gs.message = "Tout le monde passe ! Nouvelle donne..."
                gs.message_timer = time.time() + 2.5
                gs.current_player = -1
                gs.bot_delay = time.time() + 2.8
            else:
                gs.bid_turn = next_player
                gs.current_player = next_player
                gs.bot_delay = time.time() + 0.7

    # ── ÉCART (après prise) ─────────────────────────────────────
    def _do_discard(self, player: int, card: Card):
        """Le preneur écarte une carte (ne peut pas écarter un atout sauf si que des atouts)."""
        gs = self.gs
        gs.hands[player].remove(card)
        # On passe en phase de jeu
        gs.phase = Phase.PLAYING
        gs.current_player = gs.leader
        if gs.current_player != 0:
            gs.bot_delay = time.time() + 0.8

    def _ai_choose_discard(self, player: int) -> Card:
        """L'IA choisit la carte à écarter : la moins précieuse hors atout si possible."""
        gs = self.gs
        hand = gs.hands[player]
        non_trump = [c for c in hand if c.suit != gs.trump]
        pool = non_trump if non_trump else hand
        # Écarter la carte avec le moins de points, en privilégiant les petites cartes
        return min(pool, key=lambda c: (c.points(gs.trump), ORDER_NORMAL.index(c.rank) if c.suit != gs.trump else ORDER_TRUMP.index(c.rank)))

    def _discard_legal(self, hand, trump) -> list[Card]:
        """Cartes écartables : tout sauf atout, sauf si que des atouts."""
        non_trump = [c for c in hand if c.suit != trump]
        return non_trump if non_trump else hand[:]

    # ── JOUER UNE CARTE ─────────────────────────────────────────
    def _play_card(self, player: int, card: Card):
        gs = self.gs

        # Position de départ = position de la carte dans la main du joueur
        positions = self._hand_positions(gs.hands[player], player)
        start_pos = (W//2, H//2)
        for c, (cx, cy) in positions:
            if c == card:
                start_pos = (cx, cy)
                break

        gs.hands[player].remove(card)

        # Position d'arrivée = emplacement de la carte dans le pli (au centre)
        end_pos = self._trick_card_pos(player)

        gs.anim_card = card
        gs.anim_player = player
        gs.anim_start_pos = start_pos
        gs.anim_end_pos = end_pos
        gs.anim_start_time = time.time()

        # On note déjà la carte dans le pli "logique", mais elle ne sera dessinée
        # à sa place finale qu'une fois l'animation terminée (cf. _draw_trick)
        gs.trick.append((player, card))
        self._handle_belote_rebelote(player, card)
        gs.anim_pending_trick_complete = (len(gs.trick) == 4)

        # Empêche le joueur/IA suivant de jouer pendant l'animation
        gs.current_player = -1

    def _trick_card_pos(self, player_id):
        cx, cy = W//2, H//2
        offsets = {
            0: (0,  80),
            1: (-110, 0),
            2: (0, -90),
            3: (110,  0),
        }
        ox, oy = offsets[player_id]
        return (cx + ox - CARD_W//2, cy + oy - CARD_H//2)

    def _finish_card_animation(self):
        """Appelé quand l'animation de glissement se termine."""
        gs = self.gs
        gs.last_played_card = gs.anim_card
        gs.last_played_player = gs.anim_player
        gs.last_played_time = time.time()

        finished_player = gs.anim_player
        gs.anim_card = None
        gs.anim_player = -1

        if gs.anim_pending_trick_complete:
            gs.anim_pending_trick_complete = False
            # Pause avant de résoudre le pli, pour laisser voir les 4 cartes
            gs.pending_trick_resolution = True
            gs.trick_resolve_time = time.time() + gs.trick_pause_duration
        else:
            gs.current_player = (finished_player + 1) % 4
            if gs.current_player != 0:
                gs.bot_delay = time.time() + 0.55

    def _resolve_trick(self):
        gs = self.gs
        led_suit = gs.trick[0][1].suit
        winner_card = max((c for _,c in gs.trick),
                          key=lambda c: c.strength(gs.trump, led_suit))
        winner = next(p for p, c in gs.trick if c == winner_card)

        pts = sum(c.points(gs.trump) for _, c in gs.trick)
        team = 0 if winner in (0, 2) else 1
        gs.round_scores[team] += pts
        gs.tricks_won[team] += 1

        # Mémoriser les cartes jouées (mémoire IA)
        for _, c in gs.trick:
            gs.played_cards.add(c)

        # Mémoriser les "vides" : si un joueur ne suit pas la couleur demandée,
        # c'est qu'il n'en a plus aucune (règle absolue de la belote).
        for pid, c in gs.trick[1:]:
            if c.suit != led_suit:
                gs.known_voids[pid].add(led_suit)

        gs.last_trick = gs.trick[:]
        gs.last_trick_winner = winner
        gs.trick = []
        gs.leader = winner
        gs.current_player = winner
        gs.last_played_card = None
        gs.last_played_player = -1

        # Dernier pli
        if not any(gs.hands):
            gs.dix_de_der = True
            gs.round_scores[team] += 10
            self._end_round()
        else:
            if gs.current_player != 0:
                gs.bot_delay = time.time() + 0.7

    def _end_round(self):
        gs = self.gs
        taker_team = 0 if gs.taker in (0, 2) else 1
        other_team = 1 - taker_team

        total = gs.round_scores[0] + gs.round_scores[1]  # 162, ou 182 avec Belote/Rebelote

        # Vérification contrat (preneur doit avoir + de points)
        if gs.round_scores[taker_team] > gs.round_scores[other_team]:
            # Contrat rempli
            gs.scores[taker_team]  += gs.round_scores[taker_team]
            gs.scores[other_team]  += gs.round_scores[other_team]
        else:
            # Chute : les points de cartes vont aux défenseurs, mais Belote/Rebelote reste imprenable.
            gs.scores[taker_team] += gs.belote_bonus[taker_team]
            gs.scores[other_team] += 162 + gs.belote_bonus[other_team]

        gs.phase = Phase.END_ROUND

        if max(gs.scores) >= 1001:
            gs.phase = Phase.GAME_OVER

    # ── MISE À JOUR ──────────────────────────────────────────────
    def update(self):
        gs = self.gs
        now = time.time()

        # 1. Animation de glissement en cours : on attend qu'elle finisse
        if gs.anim_card is not None:
            if now - gs.anim_start_time >= gs.anim_duration:
                self._finish_card_animation()
            return  # rien d'autre ne doit se passer pendant l'animation

        # 2. Pause après un pli complet (4 cartes visibles) avant de le résoudre
        if gs.pending_trick_resolution:
            if now >= gs.trick_resolve_time:
                gs.pending_trick_resolution = False
                self._resolve_trick()
            return

        if gs.phase == Phase.BIDDING and gs.current_player != 0 and gs.current_player >= 0:
            if now >= gs.bot_delay:
                player = gs.current_player
                if gs.bid_round == 1:
                    # Tour 1 : prendre la couleur retournée ou passer
                    suit = AIPlayer.choose_trump_round1(gs.hands[player], gs.turned_card, player, gs.dealer)
                else:
                    # Tour 2 : choisir une autre couleur ou passer
                    suit = AIPlayer.choose_trump_round2(
                        gs.hands[player], gs.turned_card.suit, gs.turned_card, player, gs.dealer
                    )
                self._do_bid(player, suit)

        # Écart de l'IA après prise
        if gs.phase == Phase.DISCARDING and gs.current_player != 0 and gs.current_player >= 0:
            if now >= gs.bot_delay:
                card = self._ai_choose_discard(gs.current_player)
                self._do_discard(gs.current_player, card)

        if gs.phase == Phase.PLAYING and gs.current_player != 0 and gs.current_player >= 0:
            if now >= gs.bot_delay:
                player = gs.current_player
                hand   = gs.hands[player]
                card   = AIPlayer.choose_card(
                    hand, gs.trick, gs.trump, gs.leader, player,
                    gs.scores, gs.tricks_won,
                    played_cards=gs.played_cards,
                    taker=gs.taker,
                    round_scores=gs.round_scores,
                    known_voids=gs.known_voids
                )
                self._play_card(player, card)

        # Redistribution après double passe (tour 2, 4 passes)
        if gs.phase == Phase.BIDDING and gs.bid_round == 2 and gs.bid_passes >= 4:
            if now >= gs.bot_delay:
                self.start_new_round()

    # ── DESSIN ───────────────────────────────────────────────────
    def draw(self):
        s = self.screen
        gs = self.gs

        # Fond
        s.fill(BG)
        self._draw_felt()
        self._draw_scores()
        self._draw_trump_info()
        self._draw_player_labels()
        self._draw_hands()
        self._draw_trick()
        self._draw_last_trick_summary()

        if gs.phase == Phase.BIDDING:
            self._draw_bidding_ui()
        elif gs.phase == Phase.DISCARDING:
            self._draw_discard_ui()
        elif gs.phase == Phase.PLAYING:
            self._draw_playing_ui()
        elif gs.phase == Phase.END_ROUND:
            self._draw_end_round()
        elif gs.phase == Phase.GAME_OVER:
            self._draw_game_over()

        self._draw_message()

    def _draw_felt(self):
        # Lignes décoratives
        for i in range(0, W, 40):
            pygame.draw.line(self.screen, (0, 95, 38), (i, 0), (i, H), 1)
        for i in range(0, H, 40):
            pygame.draw.line(self.screen, (0, 95, 38), (0, i), (W, i), 1)
        # Bordure
        pygame.draw.rect(self.screen, (0, 70, 25), (0, 0, W, H), 8)

    def _draw_scores(self):
        s = self.screen
        gs = self.gs
        # Panneau score
        panel = pygame.Rect(10, 10, 200, 110)
        pygame.draw.rect(s, (0, 60, 20), panel, border_radius=10)
        pygame.draw.rect(s, GOLD, panel, 2, border_radius=10)

        t = self.font_md.render('SCORES', True, GOLD)
        s.blit(t, (panel.x + panel.w//2 - t.get_width()//2, panel.y + 8))

        colors = [GREEN_H, ORANGE]
        for i, (name, score) in enumerate(zip(['Équipe NS (Vous)', 'Équipe EO'], gs.scores)):
            t1 = self.font_sm.render(name, True, colors[i])
            t2 = self.font_lg.render(str(score), True, WHITE)
            y = panel.y + 35 + i * 38
            s.blit(t1, (panel.x + 10, y))
            s.blit(t2, (panel.x + panel.w - t2.get_width() - 10, y))

        # Objectif
        t = self.font_sm.render('Objectif : 1001 pts', True, GRAY)
        s.blit(t, (panel.x + 10, panel.y + 90))

    def _draw_trump_info(self):
        s = self.screen
        gs = self.gs
        if not gs.trump:
            return
        panel = pygame.Rect(W-180, 10, 170, 80)
        pygame.draw.rect(s, (0, 60, 20), panel, border_radius=10)
        pygame.draw.rect(s, GOLD, panel, 2, border_radius=10)

        t = self.font_md.render('Atout', True, GOLD)
        s.blit(t, (panel.x + 10, panel.y + 8))

        suit_color = SUIT_COLOR[gs.trump]
        font_big = pygame.font.SysFont('segoeuisymbol', 38)
        t_suit = font_big.render(gs.trump, True, suit_color)
        s.blit(t_suit, (panel.x + 20, panel.y + 30))

        taker_name = PLAYER_NAMES[gs.taker].split('(')[0].strip() if gs.taker >= 0 else ''
        t2 = self.font_sm.render(f'Preneur: {taker_name}', True, GRAY)
        s.blit(t2, (panel.x + 60, panel.y + 45))

    def _draw_player_labels(self):
        s = self.screen
        gs = self.gs
        positions = {
            0: (W//2, H - 140),      # Sud
            1: (80, H//2),           # Ouest
            2: (W//2, 120),          # Nord
            3: (W - 80, H//2),       # Est
        }
        badge_offsets = {
            0: (0, 22),   # sous le label Sud
            1: (0, 22),   # sous le label Ouest
            2: (0, -24),  # au-dessus du label Nord
            3: (0, 22),   # sous le label Est
        }
        for pid, (px, py) in positions.items():
            name = PLAYER_NAMES[pid]
            active = (gs.current_player == pid and gs.phase in (Phase.BIDDING, Phase.DISCARDING, Phase.PLAYING))
            color  = GOLD if active else GRAY
            bg_col = (0, 80, 30) if not active else (80, 60, 0)

            t = self.font_md.render(name, True, color)
            r = pygame.Rect(px - t.get_width()//2 - 8, py - 14, t.get_width() + 16, 26)
            pygame.draw.rect(s, bg_col, r, border_radius=6)
            if active:
                pygame.draw.rect(s, GOLD, r, 2, border_radius=6)
            s.blit(t, (px - t.get_width()//2, py - 10))

            # Badge "Donneur" — permet de vérifier visuellement la rotation
            if gs.dealer == pid:
                bx, by = badge_offsets[pid]
                badge_txt = self.font_sm.render('🂠 Donneur', True, (30, 20, 10))
                badge_rect = pygame.Rect(px + bx - badge_txt.get_width()//2 - 6,
                                         py + by - 10,
                                         badge_txt.get_width() + 12, 20)
                pygame.draw.rect(s, (210, 180, 90), badge_rect, border_radius=5)
                pygame.draw.rect(s, (140, 110, 40), badge_rect, 1, border_radius=5)
                s.blit(badge_txt, (badge_rect.centerx - badge_txt.get_width()//2,
                                   badge_rect.centery - badge_txt.get_height()//2))

    def _hand_positions(self, hand, player_id):
        n = len(hand)
        if n == 0:
            return []
        spacing = min(CARD_W + 8, (W - 200) // max(n, 1))

        if player_id == 0:  # Sud
            total_w = (n - 1) * spacing + CARD_W
            start_x = W//2 - total_w//2
            return [(c, (start_x + i * spacing, H - CARD_H - 20)) for i, c in enumerate(hand)]

        elif player_id == 2:  # Nord
            total_w = (n - 1) * spacing + CARD_W
            start_x = W//2 - total_w//2
            return [(c, (start_x + i * spacing, 15)) for i, c in enumerate(hand)]

        elif player_id == 1:  # Ouest
            start_y = H//2 - (n * 28)//2
            return [(c, (15, start_y + i * 28)) for i, c in enumerate(hand)]

        else:  # Est (3)
            start_y = H//2 - (n * 28)//2
            return [(c, (W - CARD_W - 15, start_y + i * 28)) for i, c in enumerate(hand)]

    def _draw_hands(self):
        s = self.screen
        gs = self.gs
        legal = []
        if gs.phase == Phase.PLAYING and gs.current_player == 0:
            legal = AIPlayer.legal_cards(gs.hands[0], gs.trick, gs.trump, gs.leader, 0)

        for pid in range(4):
            hand = gs.hands[pid]
            positions = self._hand_positions(hand, pid)
            face_up = (pid == 0)

            for card, (cx, cy) in positions:
                hl = (pid == 0 and card in legal)
                draw_card(s, card, cx, cy, face_up=face_up, highlight=hl)

    def _draw_trick(self):
        s = self.screen
        gs = self.gs

        # Cartes déjà posées (hors carte en cours d'animation, qui est dessinée à part)
        for pid, card in gs.trick:
            if gs.anim_card is not None and pid == gs.anim_player and card == gs.anim_card:
                continue
            x, y = self._trick_card_pos(pid)

            is_last = (gs.last_played_card == card and gs.last_played_player == pid)
            if is_last:
                age = time.time() - gs.last_played_time
                if age < gs.highlight_duration:
                    fade = 1.0 - (age / gs.highlight_duration)
                    self._draw_glow(x, y, fade)

            draw_card(s, card, x, y, face_up=True)

        # Carte en cours de glissement (main -> table)
        if gs.anim_card is not None:
            t = min(1.0, (time.time() - gs.anim_start_time) / gs.anim_duration)
            ease = 1 - (1 - t) ** 3  # ease-out cubique : démarre vite, ralentit en fin de course
            sx, sy = gs.anim_start_pos
            ex, ey = gs.anim_end_pos
            x = sx + (ex - sx) * ease
            y = sy + (ey - sy) * ease

            # Léger effet de "saut" : la carte grossit un peu puis revient à sa taille normale
            scale = 1.0 + 0.12 * (1 - abs(2*t - 1))
            self._draw_card_scaled(gs.anim_card, x, y, scale)

    def _draw_glow(self, x, y, fade):
        """Halo doré pulsant autour d'une carte pour indiquer qu'elle vient d'être jouée."""
        glow_size = CARD_W + 26
        glow = pygame.Surface((glow_size, glow_size), pygame.SRCALPHA)
        alpha = int(140 * fade)
        center = glow_size // 2
        for r in range(center, 0, -2):
            a = int(alpha * (r / center) * 0.5)
            pygame.draw.circle(glow, (255, 215, 80, a), (center, center), r)
        self.screen.blit(glow, (x + CARD_W//2 - glow_size//2, y + CARD_H//2 - glow_size//2),
                         special_flags=pygame.BLEND_RGBA_ADD)

    def _draw_card_scaled(self, card, x, y, scale):
        """Dessine une carte agrandie/réduite (utilisé pendant l'animation de glissement)."""
        if abs(scale - 1.0) < 0.01:
            draw_card(self.screen, card, int(x), int(y), face_up=True)
            return
        temp = pygame.Surface((CARD_W + 8, CARD_H + 8), pygame.SRCALPHA)
        draw_card(temp, card, 4, 4, face_up=True)
        w = int(temp.get_width() * scale)
        h = int(temp.get_height() * scale)
        scaled = pygame.transform.smoothscale(temp, (w, h))
        cx = x + CARD_W // 2 - w // 2
        cy = y + CARD_H // 2 - h // 2
        self.screen.blit(scaled, (cx, cy))

    def _draw_last_trick_summary(self):
        s = self.screen
        gs = self.gs
        if not gs.last_trick or gs.phase == Phase.PLAYING:
            return
        # Afficher résumé dernier pli en bas à gauche
        panel = pygame.Rect(10, H - 160, 220, 150)
        pygame.draw.rect(s, (0, 55, 20), panel, border_radius=8)
        pygame.draw.rect(s, (100, 140, 80), panel, 1, border_radius=8)
        t = self.font_sm.render('Dernier pli :', True, GRAY)
        s.blit(t, (panel.x + 8, panel.y + 6))
        winner_name = PLAYER_NAMES[gs.last_trick_winner].split('(')[0]
        t2 = self.font_sm.render(f'Gagné par {winner_name}', True, GOLD)
        s.blit(t2, (panel.x + 8, panel.y + 24))

        for i, (pid, card) in enumerate(gs.last_trick):
            draw_card(s, card, panel.x + 8 + i * 52, panel.y + 46, face_up=True, small=True)

    def _bid_buttons_round2(self):
        """Boutons du tour 2 : les 3 couleurs restantes + PASS."""
        gs = self.gs
        available = [s for s in SUITS if s != gs.turned_card.suit]
        buttons = {}
        bx = W//2 - (len(available) * 110 + 90) // 2
        by = H//2 + 40
        for i, suit in enumerate(available):
            buttons[suit] = pygame.Rect(bx + i * 110, by, 100, 50)
        buttons['PASS'] = pygame.Rect(bx + len(available) * 110, by, 90, 50)
        return buttons

    def _draw_discard_ui(self):
        s = self.screen
        gs = self.gs

        panel = pygame.Rect(W//2 - 260, H//2 - 60, 520, 130)
        bg = pygame.Surface((panel.w, panel.h), pygame.SRCALPHA)
        bg.fill((40, 10, 10, 220))
        s.blit(bg, panel.topleft)
        pygame.draw.rect(s, ORANGE, panel, 2, border_radius=12)

        t = self.font_xl.render('ÉCART', True, ORANGE)
        s.blit(t, (W//2 - t.get_width()//2, panel.y + 10))

        if gs.current_player == 0:
            t2 = self.font_md.render(
                'Cliquez sur une carte à écarter (pas d\'atout sauf si que des atouts)', True, WHITE)
            s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 55))
            t3 = self.font_sm.render(
                f'Atout : {gs.trump}   —   Vous avez {len(gs.hands[0])} cartes', True, GRAY)
            s.blit(t3, (W//2 - t3.get_width()//2, panel.y + 85))

            # Highlight les cartes écartables
            legal = self._discard_legal(gs.hands[0], gs.trump)
            positions = self._hand_positions(gs.hands[0], 0)
            for card, (cx, cy) in positions:
                if card in legal:
                    self._draw_glow(cx, cy, 0.7)
        else:
            taker_name = PLAYER_NAMES[gs.current_player]
            t2 = self.font_lg.render(f'{taker_name} écarte une carte...', True, GRAY)
            s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 55))

    def _draw_bidding_ui(self):
        s = self.screen
        gs = self.gs

        # Panel central
        panel = pygame.Rect(W//2 - 300, H//2 - 110, 600, 260)
        bg = pygame.Surface((panel.w, panel.h), pygame.SRCALPHA)
        bg.fill((0, 40, 10, 225))
        s.blit(bg, panel.topleft)
        pygame.draw.rect(s, GOLD, panel, 2, border_radius=12)

        # Titre
        title = f'ENCHÈRES – Tour {"1" if gs.bid_round == 1 else "2"}'
        t = self.font_xl.render(title, True, GOLD)
        s.blit(t, (W//2 - t.get_width()//2, panel.y + 10))

        # Carte retournée (toujours visible)
        if gs.turned_card:
            draw_card(s, gs.turned_card, W//2 - CARD_W//2, panel.y + 45, face_up=True)

        if gs.current_player == 0:
            if gs.bid_round == 1:
                # Tour 1 : Prendre (couleur retournée) ou Passer
                suit_color = SUIT_COLOR[gs.turned_card.suit]
                t2 = self.font_md.render(
                    f'Prendre en {gs.turned_card.suit} ou passer ?', True, WHITE)
                s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 158))

                take_rect = pygame.Rect(W//2 - 110, H//2 + 30, 100, 50)
                pass_rect = pygame.Rect(W//2 + 10,  H//2 + 30, 100, 50)

                mouse = pygame.mouse.get_pos()
                for rect, label, base_col, tc in [
                    (take_rect, f'Prendre {gs.turned_card.suit}', (30, 110, 40), suit_color),
                    (pass_rect, 'Passer', (100, 50, 50), WHITE),
                ]:
                    hov = rect.collidepoint(mouse)
                    c = tuple(min(v+40, 255) for v in base_col) if hov else base_col
                    pygame.draw.rect(s, c, rect, border_radius=8)
                    pygame.draw.rect(s, GOLD if hov else GRAY, rect, 2, border_radius=8)
                    font_b = pygame.font.SysFont('segoeuisymbol', 18, bold=True)
                    tl = font_b.render(label, True, tc)
                    s.blit(tl, (rect.centerx - tl.get_width()//2,
                                rect.centery - tl.get_height()//2))

            else:
                # Tour 2 : choisir une autre couleur ou passer
                t2 = self.font_md.render(
                    f'Tour 2 : choisissez une autre couleur ou passez', True, WHITE)
                s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 158))

                buttons = self._bid_buttons_round2()
                mouse = pygame.mouse.get_pos()
                for key, rect in buttons.items():
                    if key == 'PASS':
                        base_col, tc, label = (100, 50, 50), WHITE, 'Passer'
                    else:
                        base_col, tc, label = (30, 100, 40), SUIT_COLOR[key], key
                    hov = rect.collidepoint(mouse)
                    c = tuple(min(v+40, 255) for v in base_col) if hov else base_col
                    pygame.draw.rect(s, c, rect, border_radius=8)
                    pygame.draw.rect(s, GOLD if hov else GRAY, rect, 2, border_radius=8)
                    font_b = pygame.font.SysFont('segoeuisymbol', 26, bold=True)
                    tl = font_b.render(label, True, tc)
                    s.blit(tl, (rect.centerx - tl.get_width()//2,
                                rect.centery - tl.get_height()//2))
        else:
            if gs.current_player >= 0:
                name = PLAYER_NAMES[gs.current_player]
                tour_txt = 'choisit de prendre ou passer...' if gs.bid_round == 1 else 'choisit une couleur...'
                t2 = self.font_lg.render(f'{name} {tour_txt}', True, GRAY)
                s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 170))

        # Historique des enchères
        if gs.bid_history:
            ty = panel.y + panel.h - 55
            items = gs.bid_history[-6:]
            for j, (pid, suit, rnd) in enumerate(items):
                name_short = PLAYER_NAMES[pid].split('(')[0].strip()
                val = suit if suit else 'passe'
                col = SUIT_COLOR.get(suit, (150, 150, 150)) if suit else GRAY
                th = self.font_sm.render(f'{name_short}: {val}', True, col)
                s.blit(th, (panel.x + 12 + j * 94, ty))

    def _draw_playing_ui(self):
        s = self.screen
        gs = self.gs
        # Indicateur de tour
        if gs.current_player == 0:
            t = self.font_lg.render('→ À VOUS DE JOUER', True, GREEN_H)
            s.blit(t, (W//2 - t.get_width()//2, H - 22))

        # Scores du round en cours
        panel = pygame.Rect(10, 130, 200, 80)
        pygame.draw.rect(s, (0, 55, 20), panel, border_radius=8)
        pygame.draw.rect(s, (80, 120, 60), panel, 1, border_radius=8)
        t = self.font_sm.render('Ce tour :', True, GRAY)
        s.blit(t, (panel.x + 8, panel.y + 6))
        for i, (name, sc) in enumerate(zip(['NS', 'EO'], gs.round_scores)):
            col = GREEN_H if i == 0 else ORANGE
            t2 = self.font_md.render(f'{name}: {sc} pts', True, col)
            s.blit(t2, (panel.x + 8, panel.y + 26 + i * 25))

    def _draw_end_round(self):
        s = self.screen
        gs = self.gs

        bg = pygame.Surface((W, H), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 160))
        s.blit(bg, (0, 0))

        panel_h = 440
        panel = pygame.Rect(W//2 - 290, H//2 - 210, 580, panel_h)
        pygame.draw.rect(s, (10, 50, 20), panel, border_radius=15)
        pygame.draw.rect(s, GOLD, panel, 3, border_radius=15)

        taker_team = 0 if gs.taker in (0, 2) else 1
        other_team = 1 - taker_team
        success = gs.round_scores[taker_team] > gs.round_scores[other_team]

        y = panel.y + 15
        result_text = 'CONTRAT REMPLI !' if success else 'CHUTE !'
        result_color = GREEN_H if success else RED_C
        t = self.font_xl.render(result_text, True, result_color)
        s.blit(t, (W//2 - t.get_width()//2, y))
        y += 42

        taker_name = PLAYER_NAMES[gs.taker]
        t2 = self.font_md.render(f'Atout {gs.trump} — Preneur: {taker_name}', True, WHITE)
        s.blit(t2, (W//2 - t2.get_width()//2, y))
        y += 34

        # Points réellement marqués aux cartes (informatif)
        t_lbl = self.font_sm.render('Points aux cartes :', True, GRAY)
        s.blit(t_lbl, (W//2 - t_lbl.get_width()//2, y))
        y += 22
        for i, (team_name, rs) in enumerate(zip(['NS', 'EO'], gs.round_scores)):
            col = GREEN_H if i == 0 else ORANGE
            t3 = self.font_md.render(f'{team_name}: {rs} pts', True, col)
            s.blit(t3, (W//2 - t3.get_width()//2, y + i * 24))
        y += 24 * 2 + 10

        # Points réellement crédités au score total (diffère en cas de chute)
        if success:
            credited = list(gs.round_scores)  # contrat rempli : chacun garde ses points de cartes
        else:
            credited = [0, 0]
            credited[taker_team] = gs.belote_bonus[taker_team]
            credited[other_team] = 162 + gs.belote_bonus[other_team]

        if not success:
            t_ch = self.font_sm.render(
                'Chute : le camp preneur ne marque rien — l\'adversaire empoche les 162 points',
                True, GOLD)
            s.blit(t_ch, (W//2 - t_ch.get_width()//2, y))
            y += 20

        t_credit = self.font_md.render(
            f'Crédité au score : NS +{credited[0]}   EO +{credited[1]}', True, WHITE)
        s.blit(t_credit, (W//2 - t_credit.get_width()//2, y))
        y += 28

        if any(gs.belote_bonus):
            bonus_txt = f'Belote/Rebelote : NS +{gs.belote_bonus[0]} / EO +{gs.belote_bonus[1]}'
            t_b = self.font_sm.render(bonus_txt, True, GRAY)
            s.blit(t_b, (W//2 - t_b.get_width()//2, y))
            y += 18

        if gs.dix_de_der:
            t_d = self.font_sm.render('(+10 pts Dix de der inclus dans les points aux cartes)', True, GRAY)
            s.blit(t_d, (W//2 - t_d.get_width()//2, y))
            y += 18

        # Scores totaux
        y += 12
        pygame.draw.line(s, GOLD, (panel.x + 30, y), (panel.x + panel.w - 30, y), 1)
        y += 12
        t4 = self.font_md.render('Scores totaux :', True, GOLD)
        s.blit(t4, (W//2 - t4.get_width()//2, y))
        y += 30
        for i, (tn, sc) in enumerate(zip(['NS', 'EO'], gs.scores)):
            col = GREEN_H if i == 0 else ORANGE
            t5 = self.font_lg.render(f'{tn}: {sc} / 1001', True, col)
            s.blit(t5, (W//2 - t5.get_width()//2, y + i * 35))

        # Bouton continuer
        btn = self._end_round_button_rect()
        pygame.draw.rect(s, (30, 120, 50), btn, border_radius=10)
        pygame.draw.rect(s, GOLD, btn, 2, border_radius=10)
        t_btn = self.font_md.render('Nouvelle donne  ▶', True, WHITE)
        s.blit(t_btn, (btn.centerx - t_btn.get_width()//2, btn.centery - t_btn.get_height()//2))

    def _draw_game_over(self):
        s = self.screen
        gs = self.gs

        bg = pygame.Surface((W, H), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 190))
        s.blit(bg, (0, 0))

        panel = pygame.Rect(W//2 - 280, H//2 - 200, 560, 420)
        pygame.draw.rect(s, (10, 40, 15), panel, border_radius=18)
        pygame.draw.rect(s, GOLD, panel, 3, border_radius=18)

        winner_team = 0 if gs.scores[0] > gs.scores[1] else 1
        winner_name = 'Équipe NS (Vous !)' if winner_team == 0 else 'Équipe EO (IA)'
        winner_color = GREEN_H if winner_team == 0 else RED_C

        t = self.font_xl.render('PARTIE TERMINÉE !', True, GOLD)
        s.blit(t, (W//2 - t.get_width()//2, panel.y + 20))

        t2 = self.font_xl.render(f'🏆 {winner_name}', True, winner_color)
        s.blit(t2, (W//2 - t2.get_width()//2, panel.y + 70))

        for i, (tn, sc) in enumerate(zip(['Équipe NS', 'Équipe EO'], gs.scores)):
            col = GREEN_H if i == 0 else ORANGE
            t3 = self.font_lg.render(f'{tn}: {sc} pts', True, col)
            s.blit(t3, (W//2 - t3.get_width()//2, panel.y + 150 + i * 50))

        t_r = self.font_md.render(f'{gs.round_num} donne(s) jouée(s)', True, GRAY)
        s.blit(t_r, (W//2 - t_r.get_width()//2, panel.y + 265))

        # Bouton rejouer
        btn = pygame.Rect(W//2 - 100, panel.y + panel.h - 65, 200, 50)
        pygame.draw.rect(s, (30, 100, 50), btn, border_radius=10)
        pygame.draw.rect(s, GOLD, btn, 2, border_radius=10)
        t_btn = self.font_md.render('Rejouer  ▶', True, WHITE)
        s.blit(t_btn, (btn.centerx - t_btn.get_width()//2, btn.centery - t_btn.get_height()//2))

    def _draw_message(self):
        gs = self.gs
        if gs.message and time.time() < gs.message_timer:
            t = self.font_lg.render(gs.message, True, GOLD)
            bg = pygame.Surface((t.get_width() + 20, t.get_height() + 10), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 180))
            self.screen.blit(bg, (W//2 - t.get_width()//2 - 10, H//2 - 30))
            self.screen.blit(t, (W//2 - t.get_width()//2, H//2 - 25))


# ─────────────────────────────────────────────
#  LANCEMENT
# ─────────────────────────────────────────────
if __name__ == '__main__':
    game = BeloteGame()
    game.run()