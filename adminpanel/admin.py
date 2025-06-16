from django.contrib import admin
from .models import Profile,Category,Event,Attendee,Registration,Ticket

#Register your models here.

class AttendeeAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone_number') 

admin.site.register(Category)
admin.site.register(Event)
admin.site.register(Attendee)
admin.site.register(Registration)
admin.site.register(Ticket)

admin.site.register(Profile)