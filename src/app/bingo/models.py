import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from . import rules

CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
CODE_LENGTH = 5
NICKNAME_MAX_LENGTH = 20
MAX_CARDS = 2
AUTO_INTERVALS = (5, 8, 10, 15, 20)

rng = secrets.SystemRandom()


def generate_code():
    return ''.join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def idle_cutoff(now=None):
    return (now or timezone.now()) - timedelta(hours=settings.BINGO_ROOM_IDLE_HOURS)


class RoomQuerySet(models.QuerySet):
    def active(self, now=None):
        return self.filter(last_activity_at__gte=idle_cutoff(now))

    def expired(self, now=None):
        return self.filter(last_activity_at__lt=idle_cutoff(now))


class Room(models.Model):
    code = models.CharField(max_length=CODE_LENGTH, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_activity_at = models.DateTimeField(default=timezone.now, db_index=True)
    auto_interval = models.PositiveSmallIntegerField(null=True, blank=True)
    auto_since = models.DateTimeField(null=True, blank=True)

    objects = RoomQuerySet.as_manager()

    def __str__(self):
        return self.code

    @classmethod
    def create_with_game(cls):
        for _ in range(20):
            try:
                with transaction.atomic():
                    room = cls.objects.create(code=generate_code())
                    Game.objects.create(room=room)
                    return room
            except IntegrityError:
                continue
        raise RuntimeError('Could not find a free room code')

    def touch(self, now=None):
        now = now or timezone.now()
        Room.objects.filter(pk=self.pk).update(last_activity_at=now)
        self.last_activity_at = now


class Game(models.Model):
    STAGES = [
        (rules.WAITING, 'Esperando'),
        (rules.LINEA, 'Jugando a línea'),
        (rules.BINGO, 'Jugando a bingo'),
        (rules.FINISHED, 'Terminada'),
    ]
    PRIZE_CHOICES = [(rules.LINEA, 'Línea'), (rules.BINGO, 'Bingo')]

    room = models.OneToOneField(Room, on_delete=models.CASCADE, related_name='game')
    stage = models.CharField(max_length=10, choices=STAGES, default=rules.WAITING)
    drawn = models.JSONField(default=list)
    pause_prize = models.CharField(max_length=10, choices=PRIZE_CHOICES, null=True, blank=True)
    pause_ends_at = models.DateTimeField(null=True, blank=True)
    last_draw_at = models.DateTimeField(null=True, blank=True)
    resumed_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f'{self.room.code} ({self.stage})'

    def state(self):
        return rules.GameState(
            stage=self.stage,
            drawn=tuple(self.drawn),
            pause_prize=self.pause_prize,
            pause_ends_at=self.pause_ends_at,
        )

    def settled(self, now):
        """The state with any ended pause applied, and when play last resumed."""
        state = self.state()
        new = rules.settle(state, now)
        resumed_at = self.resumed_at
        if state.paused and not new.paused:
            resumed_at = state.pause_ends_at
        return new, resumed_at


class Player(models.Model):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='players')
    nickname = models.CharField(max_length=NICKNAME_MAX_LENGTH)
    nickname_key = models.CharField(max_length=NICKNAME_MAX_LENGTH)
    removed = models.BooleanField(default=False)
    card_count = models.PositiveSmallIntegerField(default=1)
    joined_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['joined_at', 'pk']
        constraints = [
            models.UniqueConstraint(fields=['room', 'nickname_key'], name='bingo_unique_nickname_per_room'),
        ]

    def __str__(self):
        return self.nickname


class Card(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='cards')
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='cards')
    position = models.PositiveSmallIntegerField(default=0)
    grid = models.JSONField()
    marks = models.JSONField(default=list)
    numbers_key = models.CharField(max_length=60)

    class Meta:
        ordering = ['position']
        constraints = [
            models.UniqueConstraint(fields=['game', 'numbers_key'], name='bingo_unique_card_per_game'),
            models.UniqueConstraint(fields=['game', 'player', 'position'], name='bingo_one_card_per_position'),
        ]

    def numbers(self):
        return rules.card_numbers(self.grid)


def _deal_card(game, player, position):
    """Give the player a card at this position, distinct from every other card in the game."""
    for _ in range(50):
        existing = Card.objects.filter(game=game, player=player, position=position).first()
        if existing:
            return existing
        grid = rules.generate_card(rng)
        try:
            with transaction.atomic():
                return Card.objects.create(
                    game=game, player=player, position=position,
                    grid=grid, numbers_key=rules.numbers_key(grid),
                )
        except IntegrityError:
            continue
    raise RuntimeError('Could not deal a distinct card')


def deal_cards(game, player):
    """Make the player's cards in this game match their card_count; returns them in order."""
    Card.objects.filter(game=game, player=player, position__gte=player.card_count).delete()
    return [_deal_card(game, player, position) for position in range(player.card_count)]


class Claim(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='claims')
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='claims')
    prize = models.CharField(max_length=10, choices=Game.PRIZE_CHOICES)
    position = models.PositiveSmallIntegerField(default=0)
    row = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at', 'pk']
        constraints = [
            models.UniqueConstraint(fields=['game', 'player', 'prize'], name='bingo_one_claim_per_prize'),
        ]

    def winning_numbers(self, card):
        if self.prize == rules.LINEA and self.row is not None:
            return [n for n in card.grid[self.row] if n is not None]
        return card.numbers()


class GameRecord(models.Model):
    """A lasting summary of a game that drew at least one ball.

    Filled in as the game is played; kept when the game or its room is deleted.
    """

    game = models.OneToOneField(Game, on_delete=models.SET_NULL, null=True, blank=True, related_name='record')
    room_code = models.CharField(max_length=CODE_LENGTH)
    room_created_at = models.DateTimeField()
    started_at = models.DateTimeField(db_index=True)
    last_ball_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    balls_drawn = models.PositiveSmallIntegerField(default=0)
    balls_at_linea = models.PositiveSmallIntegerField(null=True, blank=True)
    balls_at_bingo = models.PositiveSmallIntegerField(null=True, blank=True)
    players = models.JSONField(default=list)
    one_card_players = models.PositiveSmallIntegerField(default=0)
    two_card_players = models.PositiveSmallIntegerField(default=0)
    linea_winners = models.JSONField(default=list)
    bingo_winners = models.JSONField(default=list)
    invalid_claims = models.PositiveSmallIntegerField(default=0)
    auto_interval = models.PositiveSmallIntegerField(null=True, blank=True)
    players_removed = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-started_at', '-pk']

    def __str__(self):
        return f'{self.room_code} {self.started_at:%Y-%m-%d %H:%M}'

    @property
    def finished(self):
        return self.ended_at is not None

    @property
    def duration(self):
        return (self.ended_at or self.last_ball_at) - self.started_at
