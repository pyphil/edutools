from django.urls import path

from . import views

app_name = 'terminfinder'

urlpatterns = [
    path('', views.poll_list, name='poll_list'),
    path('all/', views.poll_overview, name='poll_overview'),
    path('create/', views.create_poll, name='create_poll'),
    path('<int:poll_id>/', views.poll_detail, name='poll_detail'),
    path('<int:poll_id>/edit/', views.edit_poll, name='edit_poll'),
    path('<int:poll_id>/delete/', views.delete_poll, name='delete_poll'),
    path('<int:poll_id>/invite/', views.invite, name='invite'),
    path('<int:poll_id>/mails/<str:kind>/', views.send_mails, name='send_mails'),
    path('<int:poll_id>/finalize/', views.finalize, name='finalize'),
    path('<int:poll_id>/reopen/', views.reopen, name='reopen'),
    path('<int:poll_id>/participants/<int:participant_id>/delete/', views.delete_participant,
         name='delete_participant'),
    # Links for participants
    path('p/<str:token>/', views.poll_vote, name='poll_vote'),
    path('p/<str:token>/termin.ics', views.poll_ics, name='poll_ics'),
    path('me/<str:token>/', views.personal_vote, name='personal_vote'),
]
