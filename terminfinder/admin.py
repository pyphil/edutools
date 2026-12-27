from django.contrib import admin

from .models import Poll


# Names, addresses and answers of the participants are deliberately not part of the admin area:
# only the person who created a poll may see them.
@admin.register(Poll)
class PollAdmin(admin.ModelAdmin):
    list_display = ('title', 'created_by', 'created', 'access', 'deadline')
    list_filter = ('access',)
    search_fields = ('title', 'created_by__username')
    fields = ('title', 'description', 'created_by', 'access', 'allow_maybe', 'results_public', 'deadline')
    readonly_fields = fields

    def has_add_permission(self, request):
        return False
