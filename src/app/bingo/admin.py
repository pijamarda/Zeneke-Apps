from django.contrib import admin

from .models import GameRecord, Player, Room


class PlayerInline(admin.TabularInline):
    model = Player
    fields = ('nickname', 'removed', 'joined_at')
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('code', 'stage', 'player_count', 'last_activity_at', 'created_at')
    readonly_fields = ('code', 'created_at', 'last_activity_at', 'auto_interval')
    inlines = [PlayerInline]

    @admin.display(description='stage')
    def stage(self, room):
        return room.game.get_stage_display() if hasattr(room, 'game') else '-'

    @admin.display(description='players')
    def player_count(self, room):
        return room.players.filter(removed=False).count()


class OutcomeFilter(admin.SimpleListFilter):
    title = 'outcome'
    parameter_name = 'outcome'

    def lookups(self, request, model_admin):
        return [('finished', 'Finished'), ('abandoned', 'Abandoned')]

    def queryset(self, request, queryset):
        if self.value() == 'finished':
            return queryset.filter(ended_at__isnull=False)
        if self.value() == 'abandoned':
            return queryset.filter(ended_at__isnull=True)
        return queryset


@admin.register(GameRecord)
class GameRecordAdmin(admin.ModelAdmin):
    list_display = (
        'started_at', 'room_code', 'outcome', 'duration_display', 'balls_drawn', 'balls_at_linea',
        'balls_at_bingo', 'player_count', 'winners', 'invalid_claims', 'auto_interval',
    )
    list_filter = (OutcomeFilter,)
    date_hierarchy = 'started_at'
    search_fields = ('room_code',)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name != 'id']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='outcome')
    def outcome(self, record):
        return 'Finished' if record.finished else 'Abandoned'

    @admin.display(description='duration')
    def duration_display(self, record):
        minutes, seconds = divmod(int(record.duration.total_seconds()), 60)
        return f'{minutes}m {seconds:02d}s'

    @admin.display(description='players')
    def player_count(self, record):
        return len(record.players)

    @admin.display(description='winners')
    def winners(self, record):
        parts = []
        if record.linea_winners:
            parts.append('Línea: ' + ', '.join(record.linea_winners))
        if record.bingo_winners:
            parts.append('Bingo: ' + ', '.join(record.bingo_winners))
        return ' · '.join(parts) or '-'
