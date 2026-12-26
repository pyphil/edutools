from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .models import Activity, ActivityBlock, ActivitySetting, BookedActivity
from .views import MAX_BOOKINGS


class ManageBlocksAndActivitiesRedirectTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='admin', password='x', is_staff=True)
        self.client.force_login(self.user)
        ActivitySetting.objects.create(title='Titel')
        self.url = reverse('manage_blocks_and_activities')

    def post(self, data):
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        return response['Location']

    def test_save_title_redirects_to_manage_page(self):
        self.assertEqual(self.post({'save_title': '1', 'title': 'Neu'}), self.url)

    def test_block_redirects(self):
        self.assertEqual(self.post({'add_block': '1', 'name': ''}), self.url)
        location = self.post({'add_block': '1', 'name': 'Block A', 'order': 1})
        block = ActivityBlock.objects.get(name='Block A')
        self.assertEqual(location, f'{self.url}#block-{block.id}')
        location = self.post({'save_block': '1', 'block_id': block.id, 'name': 'Block B', 'order': 1})
        self.assertEqual(location, f'{self.url}#block-{block.id}')
        location = self.post({'delete_block': '1', 'block_id': block.id})
        self.assertEqual(location, f'{self.url}#block-list')

    def test_activity_redirects(self):
        self.assertEqual(self.post({'add_activity': '1', 'offer_1': '', 'offer_2': ''}), self.url)
        location = self.post({'add_activity': '1', 'offer_1': 'Act A', 'offer_2': 'Act B', 'order': 1})
        activity = Activity.objects.get(offer_1='Act A', offer_2='Act B')
        self.assertEqual(location, f'{self.url}#activity-{activity.id}')
        location = self.post({'save_activity': '1', 'activity_id': activity.id,
                              'offer_1': 'Act C', 'offer_2': 'Act D', 'order': 1})
        self.assertEqual(location, f'{self.url}#activity-{activity.id}')
        location = self.post({'delete_activity': '1', 'activity_id': activity.id})
        self.assertEqual(location, f'{self.url}#activity-list')

    def test_save_activity_needs_both_offers(self):
        activity = Activity.objects.create(offer_1='Chemie', offer_2='Sport', order=1)
        self.post({'save_activity': '1', 'activity_id': activity.id, 'offer_1': 'Kunst', 'offer_2': '', 'order': 1})
        activity.refresh_from_db()
        self.assertEqual(str(activity), 'Chemie & Sport')
        self.assertContains(self.client.get(self.url), 'Nicht gespeichert')

    def test_booked_items_are_not_deleted(self):
        block = ActivityBlock.objects.create(name='Block A', order=1)
        activity = Activity.objects.create(offer_1='Chemie', offer_2='Sport', order=1)
        BookedActivity.objects.create(block=block, activity=activity, student_name='Kind', parents_name='Eltern')
        self.post({'delete_activity': '1', 'activity_id': activity.id})
        self.assertContains(self.client.get(self.url), '„Chemie &amp; Sport“ wurde nicht gelöscht')
        self.post({'delete_block': '1', 'block_id': block.id})
        self.assertContains(self.client.get(self.url), '„Block A“ wurde nicht gelöscht')
        self.assertEqual(BookedActivity.objects.count(), 1)


class BookingTests(TestCase):
    def setUp(self):
        ActivitySetting.objects.create(title='Tag der offenen Tür', booking_open=True)
        self.late = ActivityBlock.objects.create(name='Spät', order=2)
        self.early = ActivityBlock.objects.create(name='Früh', order=1)

    def book(self, activity, student_name='Kind'):
        return self.client.post(f"{reverse('activity')}?block={self.early.id}", {
            'select_activity': activity.id, 'student_name': student_name, 'parents_name': 'Eltern'})

    def test_blocks_follow_order(self):
        response = self.client.get(reverse('activity'))
        self.assertEqual(list(response.context['blocks']), [self.early, self.late])

    def test_titles_with_ampersand_are_bookable(self):
        activity = Activity.objects.create(offer_1='R&B-Tanz', offer_2='Kunst & Design')
        response = self.client.get(reverse('activity'))
        self.assertContains(response, '<small>Angebot 1</small>R&amp;B-Tanz')
        self.assertContains(response, '<small>Angebot 2</small>Kunst &amp; Design')
        self.assertRedirects(self.book(activity), reverse('success'))

    def test_missing_second_offer_is_bookable(self):
        activity = Activity.objects.create(offer_1='Schulführung')
        self.assertNotContains(self.client.get(reverse('activity')), 'Angebot 2')
        self.assertRedirects(self.book(activity), reverse('success'))

    def test_booking_stops_at_limit(self):
        activity = Activity.objects.create(offer_1='Chemie', offer_2='Sport')
        for number in range(MAX_BOOKINGS):
            self.assertEqual(self.book(activity, f'Kind {number}').status_code, 302)
        self.assertContains(self.book(activity, 'Zu spät'), 'ist ausgebucht')
        self.assertEqual(BookedActivity.objects.count(), MAX_BOOKINGS)
        response = self.client.get(f"{reverse('activity')}?block={self.early.id}")
        self.assertTrue(response.context['activities'][0].is_full)
        response = self.client.get(f"{reverse('activity')}?block={self.late.id}")
        self.assertFalse(response.context['activities'][0].is_full)


class BookingOpenTests(TestCase):
    def setUp(self):
        self.block = ActivityBlock.objects.create(name='Block A', order=1)
        self.activity = Activity.objects.create(offer_1='Chemie', offer_2='Sport', order=1)
        self.url = reverse('activity')
        self.manage_url = reverse('manage_bookings')
        self.manager = get_user_model().objects.create_user(username='manager', password='x')
        self.manager.groups.add(Group.objects.get_or_create(name='activity_admin')[0])
        self.teacher = get_user_model().objects.create_user(username='teacher', password='x')

    def book(self):
        return self.client.post(self.url, {
            'select_activity': self.activity.id, 'student_name': 'Kind', 'parents_name': 'Eltern'})

    def test_closed_by_default(self):
        ActivitySetting.objects.create(title='Infotag')
        for user in (None, self.teacher):
            if user:
                self.client.force_login(user)
            response = self.client.get(self.url)
            self.assertContains(response, 'Infotag')
            self.assertContains(response, 'zurzeit nicht freigeschaltet')
            self.assertNotContains(response, 'Chemie')
            self.assertContains(self.book(), 'zurzeit nicht freigeschaltet')
        self.assertEqual(BookedActivity.objects.count(), 0)

    def test_manager_can_book_while_closed(self):
        self.client.force_login(self.manager)
        self.assertContains(self.client.get(self.url), 'nach außen gesperrt')
        self.assertRedirects(self.book(), reverse('success'))

    def test_open_and_close(self):
        # ohne Einstellungszeile, wie bei einer neuen Installation
        manager = Client()
        manager.force_login(self.manager)
        self.assertRedirects(manager.post(self.manage_url, {'set_booking_open': '1'}), self.manage_url)
        self.assertContains(self.client.get(self.url), 'Chemie')
        self.assertRedirects(self.book(), reverse('success'))
        manager.post(reverse('manage_blocks_and_activities'), {'save_title': '1', 'title': 'Infotag'})
        self.assertTrue(ActivitySetting.objects.get().booking_open)
        manager.post(self.manage_url, {'set_booking_open': '0'})
        self.assertContains(self.client.get(self.url), 'zurzeit nicht freigeschaltet')

    def test_only_managers_open_the_booking(self):
        self.client.post(self.manage_url, {'set_booking_open': '1'})
        self.client.force_login(self.teacher)
        self.client.post(self.manage_url, {'set_booking_open': '1'})
        self.assertFalse(ActivitySetting.get().booking_open)

    def test_managers_see_link_to_management(self):
        manage_urls = (self.manage_url, reverse('manage_blocks_and_activities'))
        self.client.force_login(self.teacher)
        for link in manage_urls:
            self.assertNotContains(self.client.get(reverse('activity_lists')), f'href="{link}"')
        self.client.force_login(self.manager)
        for url in (self.url, reverse('activity_lists'), *manage_urls):
            for link in manage_urls:
                self.assertContains(self.client.get(url), f'href="{link}"')


class DeleteBookingsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='admin', password='x', is_staff=True)
        self.client.force_login(self.user)
        self.url = reverse('manage_bookings')
        block = ActivityBlock.objects.create(name='Block A', order=1)
        activity = Activity.objects.create(offer_1='Chemie', offer_2='Sport', order=1)
        self.first, self.second = [
            BookedActivity.objects.create(block=block, activity=activity, student_name=name, parents_name='Eltern')
            for name in ("Mia O'Neill", 'Ben')]

    def test_delete_single_booking(self):
        self.assertContains(self.client.get(self.url), '<span id="booking-count">2</span>')
        for _ in range(2):  # der zweite Klick darf keinen Fehler auslösen
            response = self.client.post(self.url, {'delete_booking': self.first.id})
            self.assertRedirects(response, f'{self.url}#booking-list')
        self.assertEqual(list(BookedActivity.objects.all()), [self.second])

    def test_delete_all_needs_confirmation(self):
        self.client.post(self.url, {'delete_all_bookings': '', 'confirm': 'ja'})
        self.assertEqual(BookedActivity.objects.count(), 2)
        self.client.post(self.url, {'delete_all_bookings': '', 'confirm': 'löschen'})
        self.assertEqual(BookedActivity.objects.count(), 0)
        self.assertEqual((ActivityBlock.objects.count(), Activity.objects.count()), (1, 1))
        self.assertContains(self.client.get(self.url), '2 Buchungen wurden gelöscht.')

    def test_offers_are_listed_separately(self):
        for url in (self.url, reverse('activity_lists')):
            response = self.client.get(url)
            self.assertContains(response, '<li>Chemie</li>', count=2)
            self.assertContains(response, '<li>Sport</li>', count=2)

    def test_search_field_only_with_bookings(self):
        self.assertContains(self.client.get(self.url), 'id="booking-search"')
        BookedActivity.objects.all().delete()
        self.assertNotContains(self.client.get(self.url), 'booking-search')

    def test_only_managers_delete(self):
        teacher = get_user_model().objects.create_user(username='teacher', password='x')
        anonymous, logged_in = Client(), Client()
        logged_in.force_login(teacher)
        for client in (anonymous, logged_in):
            client.post(self.url, {'delete_booking': self.first.id})
            client.post(self.url, {'delete_all_bookings': '', 'confirm': 'LÖSCHEN'})
        self.assertEqual(BookedActivity.objects.count(), 2)

    def test_success_page_after_deletion(self):
        session = self.client.session
        session['last_booking_id'] = self.first.id
        session.save()
        response = self.client.get(reverse('success'))
        self.assertContains(response, '<li>Chemie</li>')
        self.assertContains(response, '<li>Sport</li>')
        self.first.delete()
        self.assertRedirects(self.client.get(reverse('success')), reverse('activity'))


class SplitOffersMigrationTests(TransactionTestCase):
    before = [('activity', '0007_rename_activitysettings_activitysetting')]
    after = [('activity', '0008_split_offers')]

    def migrate(self, target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return MigrationExecutor(connection).loader.project_state(target).apps

    def tearDown(self):
        # wieder auf den neuesten Stand, nicht nur bis 0008
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes('activity'))

    def test_split_and_back(self):
        apps = self.migrate(self.before)
        names = {
            'Chemie & Sport': ('Chemie', 'Sport'),
            'Chemie&Sport': ('Chemie', 'Sport'),
            'R&B-Tanz & Sport': ('R&B-Tanz', 'Sport'),
            'Schulführung': ('Schulführung', ''),
            'Kunst & Design & Sport': ('Kunst & Design & Sport', ''),
            'Chemie & ': ('Chemie &', ''),
        }
        model = apps.get_model('activity', 'Activity')
        ids = {name: model.objects.create(name=name, order=3).id for name in names}
        block = apps.get_model('activity', 'ActivityBlock').objects.create(name='Block')
        booking = apps.get_model('activity', 'BookedActivity').objects.create(
            block=block, activity_id=ids['Chemie & Sport'], student_name='Kind', parents_name='Eltern')

        self.migrate(self.after)
        for name, offers in names.items():
            activity = Activity.objects.get(id=ids[name])
            self.assertEqual((activity.offer_1, activity.offer_2), offers)
            self.assertEqual(activity.order, 3)
        self.assertEqual(str(BookedActivity.objects.get(id=booking.id).activity), 'Chemie & Sport')

        apps = self.migrate(self.before)
        model = apps.get_model('activity', 'Activity')
        self.assertEqual(model.objects.get(id=ids['Chemie&Sport']).name, 'Chemie & Sport')
        self.assertEqual(model.objects.get(id=ids['Kunst & Design & Sport']).name, 'Kunst & Design & Sport')
