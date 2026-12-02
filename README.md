# vuz-frameworks – трекер прогресса обучения

## 1. Назначение

Приложение для планирования обучения и отслеживания прогресса по курсам и
темам. Консольная версия (ПР3) дополнена веб-интерфейсом на Django (ПР5),
в ПР6 веб-интерфейс переведён на шаблоны Django, в ПР7 данные веб-части
перенесены из JSON-файлов в базу данных SQLite, в ПР9 слой доступа к
данным переведён с ручных SQL-запросов на модели и Django ORM, а в ПР10
настроена административная панель Django, добавлены статусы прогресса,
адреса курсов по slug, вычисляемое поле, контекстный процессор и
анализ SQL-запросов в Django Debug Toolbar. В ПР11 добавлены формы
Django: фильтрация списка прогресса, создание, редактирование и отмена
записи о прогрессе, загрузка изображения курса.

Возможности:

* просмотр списка курсов и информации о конкретном курсе в браузере;
* вход за конкретного студента по имени (без пароля) и страница «Мои курсы»
  с личным прогрессом;
* просмотр темы курса с текстом и списка пользователей, прошедших тему;
* отметка темы пройденной вошедшим студентом (сохраняется в базе SQLite);
* просмотр прогресса пользователей по курсам и детальной карточки прогресса;
* поиск курсов, которые студент ещё не начал (ПР7);
* статистика: общие показатели, студенты и курсы, популярные курсы (ПР7);
* поиск курсов по названию курса и темы (ПР9);
* список прогресса с фильтрами, поиском, сортировкой и постраничным
  выводом (ПР9);
* административная панель `/admin/` для студентов, курсов, тем и прогресса
  (ПР10);
* статусы прогресса «В процессе», «Завершено», «Прекращено» (ПР10);
* адреса курсов вида `/courses/razrabotka-na-python-1/` (ПР10);
* формы Django (ПР11): фильтр списка прогресса, создание и редактирование
  записи о прогрессе с проверкой даты и занятости, прекращение записи
  через POST, загрузка изображения курса;
* (консоль) добавление курса, отметка темы пройденной, поиск курсов,
  фильтрация и сортировка по прогрессу – работает с JSON-файлами.

## 2. Используемые технологии

* Python 3.10+;
* Django 5.2 – веб-фреймворк;
* Django Template Language (DTL) – шаблоны страниц;
* SQLite – база данных; доступ к данным через Django ORM (модели и
  миграции, ПР9);
* SQL и `sqlite3` – предыдущая реализация (ПР7), остаётся в каталогах
  `sql/` и `db/`, а также используется скриптом переноса данных;
* HTML5, CSS3, Bootstrap 5.3 (через CDN), JavaScript – интерфейс;
* JSON – исходные данные проекта и данные консольной версии;
* Pillow – обработка и проверка изображений (`ImageField`, ПР11);
* Django Admin – управление данными (ПР10); Unidecode – транслитерация
  для slug; Django Debug Toolbar – анализ SQL-запросов (ПР10);
* pytest и pytest-django – автоматизированные тесты;
* flake8, autopep8, pyright (движок Pylance) – проверка качества кода;
* Git.

## 3. Предметная область

Основные сущности:

* `User` – пользователь системы (студент);
* `Course` – учебный курс;
* `Theme` – тема курса;
* `Progress` – прогресс конкретного пользователя по конкретному курсу.

Связи между объектами:

```text
User
 └── Progress
      ├── User → пользователь
      └── Course → курс
                    └── Theme[] → темы курса
```

Один пользователь может изучать несколько курсов, поэтому у него может быть
несколько объектов `Progress`.

### Классы предметной области (ПР3)

Классы `User`, `Course`, `Theme`, `Progress` из каталога `models/` остаются
основой консольной версии и JSON-хранилища:

* `User` – `id`, `name`, `email`, `progresses`; методы `add_progress()`,
  `get_progress()`, `from_data()`, `to_data()`;
* `Course` – `id`, `name`, `themes`; методы `add_theme()`, `get_theme()`,
  `get_theme_by_id()`, `calculate_progress()`, `from_data()`, `to_data()`;
* `Theme` – `id`, `name`, `content`; методы `from_data()`, `to_data()`;
* `Progress` – `id`, `user`, `course`, `completed_theme_ids`; методы
  `mark_theme_completed()`, `is_theme_completed()`, `calculate_percent()`,
  `to_data()`.

Веб-часть после ПР9 эти классы не использует: страницы получают данные
из моделей Django (разделы 4 и 5), а процент прохождения считает ORM-запрос.

## 4. Модели Django и ORM (ПР9)

### 4.1. Стратегия перехода

Выбран вариант 2 из методических указаний: таблицы создаёт Django
(миграциями), а данные переносятся из прежней базы.

| Аспект | ПР7 | ПР9 |
|---|---|---|
| Описание структуры | `sql/schema.sql` | модели в `models.py` приложений |
| Изменение структуры | правка схемы вручную | миграции Django |
| Подключение к базе | `sqlite3.connect()` | менеджер `objects` модели |
| Получение данных | SQL из `sql/queries.sql` | `filter()`, `annotate()` и др. |
| Связанные данные | `JOIN` в SQL | `select_related()`, обратные связи |
| Результат запроса | `sqlite3.Row` | объекты моделей (или словари `values()`) |

* `data/tracker.sqlite` – исходная база ПР7. Она **не меняется**: скрипты
  открывают её только для чтения;
* `db.sqlite3` – целевая база Django (`DATABASES` в `tracker/settings.py`).
  В Git она не хранится (см. `.gitignore`): создаётся командами раздела 11.

Цепочка работы с данными:

```text
Представление → Django ORM → SQL → SQLite → объекты моделей → шаблон
```

### 4.2. Модели и связи

| Модель | Приложение | Поля | Связи |
|---|---|---|---|
| `User` (студент) | `accounts` | `name` (уникально), `email` (уникально), `created_at`, `updated_at` | `user.progresses` – обратная связь |
| `Course` | `catalog` | `name`, `image` (необязательное изображение), `slug` (уникальный, формируется автоматически), `duration_hours`, `is_long` (`GeneratedField`), даты | `course.themes`, `course.progresses` |
| `Theme` | `catalog` | `course` (FK), `number`, `name`, `content` (необязательное, по умолчанию `""`), даты | `theme.course`, `theme.completed_marks`, `theme.completed_in` |
| `Progress` | `progress` | `user` (FK), `course` (FK), `start_date`, `status` (`TextChoices`), `completed_themes` (M2M), даты | `progress.completed_marks` |
| `CompletedTheme` | `progress` | `progress` (FK), `theme` (FK), `completed_at` (`DateField`, допускает `NULL`) | модель связи M2M (`through`) |

```text
User ──< Progress >── Course ──< Theme
              │                     │
              └──< CompletedTheme >─┘
```

* связи «многие к одному» – `ForeignKey` с `related_name`;
* «многие ко многим» между `Progress` и `Theme` – `ManyToManyField` с
  `through="CompletedTheme"`: у связи есть собственное поле (дата отметки);
* ограничения уникальности: пара `(course, number)` в `Theme`, пара
  `(user, course)` в `Progress` – только для активных записей (условное
  ограничение, ПР11), пара `(progress, theme)` в `CompletedTheme`;
* абстрактная модель `homepage.models.TimeStampedModel` (`created_at` с
  `auto_now_add`, `updated_at` с `auto_now`) наследуется моделями `User`,
  `Course`, `Theme`, `Progress`; своей таблицы у неё нет;
* первичные ключи – автоматические `id` (`BigAutoField`);
* у `Progress` есть методы `mark_completed(theme, day)` (создаёт отметку,
  повторный вызов ничего не меняет) и `unmark_completed(theme)`; у
  менеджеров – готовые выборки: `Course.objects.search()`,
  `Course.objects.not_started_by()`, `Progress.objects.with_stats()`.

Поведение при удалении (`on_delete`):

| Связь | Правило | Почему |
|---|---|---|
| `Progress.user`, `Progress.course` | `PROTECT` | пока есть прогресс, студента и курс удалить нельзя: история не теряется |
| `CompletedTheme.theme` | `PROTECT` | тему с отметками удалить нельзя |
| `CompletedTheme.progress` | `CASCADE` | отметки – часть прогресса и удаляются вместе с ним |
| `Theme.course` | `CASCADE` | тема без курса не существует (если на неё нет отметок) |

### 4.3. Миграции

```text
python manage.py makemigrations accounts catalog progress
python manage.py showmigrations
python manage.py sqlmigrate catalog 0001
python manage.py migrate
python manage.py makemigrations --check
```

`makemigrations` создаёт файлы `*/migrations/0001_initial.py` по моделям, но
базу не меняет; `migrate` применяет их и создаёт таблицы; `sqlmigrate`
показывает SQL миграции без выполнения; `makemigrations --check` сообщает,
если модели изменились, а миграция не создана. Файлы миграций хранятся в Git.

### 4.4. Перенос данных из базы ПР7

```text
python db/inspect_source_db.py
python db/import_sqlite_to_orm.py
```

* `db/inspect_source_db.py` показывает таблицы, столбцы и число записей
  исходной базы (только чтение);
* `db/import_sqlite_to_orm.py` проверяет ссылки в исходной базе и переносит
  данные через ORM одной транзакцией в порядке «студенты, курсы → темы →
  прогресс → отметки». Идентификаторы сохраняются, поэтому связи остаются
  прежними; даты `YYYY-MM-DD` превращаются в `date`, `NULL` остаётся пустым.
  Скрипт можно запускать повторно: `update_or_create()` обновляет записи
  с теми же ключами и не создаёт дубликатов. В конце сравнивается число
  записей: 2 студента, 2 курса, 9 тем, 3 записи о прогрессе, 6 отметок.

Второй способ наполнения базы – fixture (`dumpdata` / `loaddata`):

```text
python manage.py loaddata tracker.json
python manage.py dumpdata accounts catalog progress --indent 2 -o fixtures/tracker.json
```

Файл `fixtures/tracker.json` используют и тесты.

### 4.5. ORM-запросы проекта

| № | Выражение | Где используется | Что показывает |
|---|---|---|---|
| 1 | `Course.objects.order_by("-id")[:3]` | главная | сортировка, срез (`LIMIT`) |
| 2 | `get_object_or_404(Course, pk=course_id)` | страницы курса, темы | получение объекта, 404 |
| 3 | `Theme.objects.get(course=course, number=theme_id)` | отметка темы | `get()` по двум условиям, `DoesNotExist` |
| 4 | `Theme.objects.filter(course=course).order_by("number")` | страница курса | фильтр по одному условию |
| 5 | `Progress.objects.filter(user_id=...)`, `.filter(course_id=...)` | список прогресса | фильтры по нескольким условиям |
| 6 | `.filter(Q(user__name__icontains=q) \| Q(course__name__icontains=q))` | список прогресса | поиск по нескольким полям, поля связанных моделей |
| 7 | `.filter(percent__gte=100)` / `percent__lt=100` | список прогресса | фильтр по вычисляемому полю |
| 8 | `Course.objects.exclude(progresses__user=user)` | «не начатые» курсы | `exclude()` по обратной связи |
| 9 | `Course.objects.search(q)`: `Q(name__icontains=q) \| Q(pk__in=Theme...values("course_id"))` | список курсов | поиск по строке и по темам (подзапрос) |
| 10 | `User.objects.filter(name__iexact=name).first()` | вход | поиск без учёта регистра |
| 11 | `order_by(*SORT_FIELDS[sort])` | список прогресса | сортировка по нескольким полям из разрешённого словаря |
| 12 | `Progress.objects.select_related("user", "course")` | карточка прогресса | связанные объекты одним запросом |
| 13 | `.annotate(user_name=F("user__name"), ...).values(...)` | список прогресса | `annotate`, `F`, `values()` |
| 14 | `CompletedTheme.objects.filter(theme=theme).values_list("progress__user__name", flat=True)` | страница темы | поле через две связи |
| 15 | `themes.annotate(completed=Exists(CompletedTheme.objects.filter(..., theme=OuterRef("pk"))))` | курс, прогресс | `Exists` и `OuterRef` |
| 16 | `Progress.objects.with_stats()`: `Count(..., distinct=True)`, `Round`, `NullIf`, `Coalesce` | списки прогресса, «Мои курсы» | процент прохождения |
| 17 | `annotate_counts(Course.objects...)` | список курсов | `Count` по двум связям, курсы без тем и студентов сохраняются |
| 18 | `CompletedTheme.objects.aggregate(Count("pk"), Count("completed_at"))` | статистика | `aggregate`, `COUNT(*)` и `COUNT(поле)` |
| 19 | `Course.objects.annotate(n=Count("themes")).aggregate(Min, Max, Avg, Sum)` | статистика | агрегат по аннотации |
| 20 | `Course.objects.annotate(students_count=Count("progresses")).filter(students_count__gte=N)` | статистика | группировка с порогом (`HAVING`) |
| 21 | `Paginator(progresses, per_page).get_page(page)` | список прогресса | пагинация |
| 22 | `Progress.objects.get_or_create(...)`, `CompletedTheme.objects.get_or_create(...)` | отметка темы | создание записей |
| 23 | `Progress.objects.filter(...).delete()`, `unmark_completed()` | модель, shell | удаление |
| 24 | `Model.objects.count()`, `.exists()` | главная, статистика, тема | подсчёт, проверка наличия |

Обработка ошибок: параметры страниц проверяются (`parse_int` отбрасывает
нечисла и числа, не помещающиеся в `INTEGER` SQLite); сортировка и размер
страницы выбираются только из разрешённых значений, поэтому произвольный
текст из адреса в `order_by()` не попадает; `Paginator.get_page()` не падает
на неверном номере страницы; пустые результаты показываются сообщением.

Поиск без учёта регистра для кириллицы: встроенный `LIKE` в SQLite
различает регистр у кириллицы, поэтому `icontains`/`iexact` по умолчанию не
нашли бы «анна» среди «Анна». Модуль `homepage/sqlite_like.py` подменяет
функцию `like()` в каждом новом соединении (подключается в
`HomepageConfig.ready()`), после чего обычные «i»-операции ORM работают
для любых букв.

### 4.6. Проверка в Django shell

```text
python manage.py shell
```

```python
from accounts.models import User
from catalog.models import Course, Theme
from progress.models import CompletedTheme, Progress

student = User.objects.create(name="Пётр", email="petr@example.com")  # создание
student.email = "new@example.com"; student.save()                     # изменение
student.delete()                                                      # удаление

Course.objects.filter(name__icontains="go")          # фильтр
Course.objects.get(pk=1).themes.all()                # обратная связь
progress = Progress.objects.select_related("user", "course").get(pk=1)
progress.user.name, progress.course.name             # прямая связь
Progress.objects.get(pk=1).completed_themes.all()    # многие ко многим
```

## 5. Административная панель и доработка моделей (ПР10)

В ПР10 проект Roomly из методички перенесён на предметную область
трекера: помещение (Room) – курс (`Course`), бронирование (Booking) –
прогресс студента (`Progress`), пользователь – студент (`User`).

### 5.1. Административная панель

Адрес `/admin/`. Суперпользователь создаётся командой
`python manage.py createsuperuser` (пароль в проекте не хранится).
Язык интерфейса – русский (`LANGUAGE_CODE = "ru-RU"`), названия
приложений заданы через `AppConfig.verbose_name` («Студенты», «Каталог
курсов», «Прогресс обучения»), названия моделей и полей – через
`verbose_name`, заголовки сайта – в `homepage/admin.py`.

| Модель | Настройки `ModelAdmin` |
|---|---|
| `User` | `list_display` (имя, email, число курсов, дата), поиск по имени и email, фильтр по дате, `ordering`, `list_per_page`, inline «Прогресс» (`TabularInline`, без удаления, со ссылкой на запись) |
| `Course` | столбцы с числом тем и студентов (аннотации в `get_queryset()`), `list_editable` для длительности, поиск по названию курса и тем, фильтры по `is_long` и дате, `readonly_fields` (`slug`, `is_long`), inline тем и прогресса, столбец «Страница на сайте», ссылка «Смотреть на сайте» через `get_absolute_url()` |
| `Theme` | поиск по названию, тексту и курсу, фильтр по курсу, `list_select_related`, `autocomplete_fields` |
| `Progress` | столбцы (студент, курс, статус, процент), фильтры по статусу, курсу и дате, поиск по студенту и курсу, `date_hierarchy`, `list_select_related`, `autocomplete_fields`, inline пройденных тем, массовые действия «Прекратить» и «Возобновить» |

Ограничения. Админ-панель не заменяет бизнес-правила: проверку «тема
принадлежит курсу прогресса» выполняет `CompletedTheme.clean()` (она
работает и в формах админки), а запрет удаления связанных данных – `PROTECT`
в моделях. Права доступа (`view/add/change/delete`) настраиваются группами
в самой панели; ограничения `readonly_fields` действуют только на формы
админки.

### 5.2. Статусы прогресса (`TextChoices`)

`Progress.Status`: `ACTIVE` («В процессе»), `COMPLETED` («Завершено»),
`DROPPED` («Прекращено»). В базе хранится код (`active`, `completed`,
`dropped`), в интерфейсе – подпись (`get_status_display`).

* `ProgressQuerySet` (`progress/models.py`) содержит `active()`,
  `dropped()`, `completed()`, `started_on(day)` (аналог `for_date()`) и
  `with_stats()`; `ProgressManager` передаёт их в `Progress.objects`;
* `Progress.sync_status()` приводит статус в соответствие с отметками:
  пройдены все темы – `COMPLETED`, иначе `ACTIVE` (вызывается из
  `mark_completed()` и `unmark_completed()`); `drop()` прекращает прогресс,
  `resume()` возобновляет; запись и отметки при этом не удаляются;
* `Course.objects.available_for(student)` – курсы, которые студент может
  начать: исключаются курсы с активным или завершённым прогрессом,
  прекращённый прогресс курс не блокирует (аналог свободных помещений);
* статистика (`/progress/statistics/`) считает записи по статусам через
  `aggregate(Count("id", filter=Q(status=...)))`, список прогресса фильтруется
  по статусу вместе с поиском, сортировкой и пагинацией.

Булева поля «отменено» в проекте не было, поэтому миграция данных
`progress/migrations/0003_migrate_progress_statuses.py` выводит статус из
отметок: прогресс, где пройдены все темы курса, становится «Завершено»,
остальные – «В процессе». Обратная операция – `RunPython.noop`.

### 5.3. Slug и `get_absolute_url()`

* поле `Course.slug` (`SlugField`, `unique=True`, `editable=False`)
  формируется в `Course.save()`: `unidecode()` транслитерирует название,
  `slugify()` приводит его к виду для URL, в конец дописывается первичный
  ключ (`razrabotka-na-python-1`); при переименовании курса адрес не
  меняется;
* миграции: `catalog/0002` добавляет поле, `0003` заполняет его у
  существующих курсов (`RunPython`), `0004` включает уникальность;
* маршруты `/courses/<slug:slug>/`, `/courses/<slug:slug>/themes/<int:theme_id>/`
  и `.../complete/`; `Course.get_absolute_url()` строит адрес через
  `reverse("catalog:course_detail", kwargs={"slug": ...})`; шаблоны используют
  `{{ course.get_absolute_url }}` или `{% url ... course.slug ... %}`;
* старые адреса `/courses/<число>/` и `/courses/<число>/themes/<число>/`
  перенаправляют (301) на новые, поэтому ссылки не ломаются;
* несуществующий slug даёт страницу 404 через `get_object_or_404()`.

### 5.4. Вычисляемое поле `GeneratedField`

`Course.duration_hours` – длительность курса в часах (подсказка
`help_text`), `Course.is_long` – признак «длинный курс» (не менее 40 часов):

```python
is_long = models.GeneratedField(
    expression=Case(
        When(duration_hours__gte=40, then=Value(True)),
        default=Value(False),
        output_field=models.BooleanField(),
    ),
    output_field=models.BooleanField(),
    db_persist=True,
)
```

`db_persist=True` означает, что значение вычисляет и хранит сама база
данных (в SQLite – сохраняемый генерируемый столбец, нужна версия SQLite
3.31+); при изменении `duration_hours` оно пересчитывается. Перенесённые курсы получают длительность по умолчанию (20 ч); в
тестовой базе и fixture – 30 и 60 ч. Поле нельзя
редактировать вручную, после сохранения значение читают через
`refresh_from_db()`.

### 5.5. Контекстный процессор

`homepage.context_processors.site_info` возвращает `site_name` и
`courses_total` и подключён в `TEMPLATES[0]["OPTIONS"]["context_processors"]`.
Значения выводятся в подвале `templates/base.html` на всех страницах.
В отличие от `context` в `view`, процессор срабатывает при каждом `render()`
и не требует повторения кода в представлениях.

### 5.6. Django Debug Toolbar и анализ SQL

Панель подключается в `tracker/settings.py` только при `DEBUG = True` и
если пакет установлен (`pip install django-debug-toolbar`): приложение
`debug_toolbar`, `DebugToolbarMiddleware`, `INTERNAL_IPS = ["127.0.0.1"]`,
маршрут `__debug__/` (см. `tracker/urls.py`). Для проверки откройте страницу
в браузере и вкладку SQL справа.

Ожидаемая картина по страницам:

| Страница | Запросы |
|---|---|
| `/progress/` | один запрос `COUNT(*)` (пагинатор), один запрос текущей страницы со `JOIN` (значения `user_name` и `course_name` получены через `annotate(F())` и `values()`, поэтому `select_related()` не нужен), запросы для списков в форме фильтра и общий запрос процессора на число курсов |
| `/progress/<id>/` | один запрос карточки с `select_related("user", "course")` – соединения с таблицами студента и курса, затем один запрос тем с `Exists()` |
| `/my/` | один запрос прогресса с `select_related("course")` и один запрос доступных курсов |

Признак проблемы N+1 – одинаковые запросы, повторяющиеся для каждой строки.
Число запросов контролируют тесты `tests/test_pr10.py`
(`CaptureQueriesContext`): оно не растёт при увеличении числа записей.
Скриншоты Debug Toolbar нужно сделать самостоятельно при запуске сервера.

## 6. Формы Django (ПР11)

Методичка написана на примере Roomly; в трекере «бронированию» соответствует
запись о прогрессе (`Progress`: студент проходит курс), «помещению» – курс,
«отмене» – прекращение записи (`Progress.drop()`).

### 6.1. Формы проекта

| Форма | Файл | Назначение |
|---|---|---|
| `ProgressFilterForm` (`forms.Form`) | `progress/forms.py` | фильтры, поиск, сортировка и размер страницы списка `/progress/` (данные из `request.GET`) |
| `ProgressForm` (`forms.ModelForm`) | `progress/forms.py` | создание и редактирование записи о прогрессе (поля `user`, `course`, `start_date`) |
| `CourseImageForm` (`forms.ModelForm`) | `catalog/forms.py` | загрузка и замена изображения курса |
| `BootstrapForm`, `BootstrapModelForm` | `homepage/forms.py` | общие базовые классы: CSS-классы Bootstrap для всех полей |

`Form` не связана с моделью и только проверяет данные, `ModelForm` строится
по модели (`Meta.model`, `Meta.fields`) и умеет `save()`. Статус записи в
`ProgressForm` не входит: его меняют методы модели, а не пользовательский
ввод.

### 6.2. Фильтрация через GET

`progress_list()` создаёт `ProgressFilterForm(request.GET or None)`: без
параметров форма не связана (`is_bound == False`), фильтры не применяются.
Поля `q`, `student`, `course`, `status`, `start_date`, `sort`, `per_page`
необязательны; `DateField`, `ModelChoiceField`, `ChoiceField` и
`TypedChoiceField` проверяют тип, существование объекта и допустимость
значения. Значения берутся только из `cleaned_data`; после неудачной
проверки там остаются лишь корректные поля, поэтому ошибочное значение
в запрос не попадает, а страница показывает сообщение и ошибки полей.
GET используется потому, что фильтр ничего не изменяет, а адрес можно
сохранить и отправить. Номер страницы (`page`) в форму не входит.

### 6.3. Создание и редактирование (ModelForm)

* `/progress/create/`: GET показывает пустую форму с начальной датой
  (сегодня) и выбранным вошедшим студентом, POST проверяет данные,
  вызывает `form.save()` и перенаправляет на карточку записи (при ошибке
  форма показывается снова с введёнными значениями);
* `/progress/<id>/edit/`: запись передаётся как `instance`, поэтому форма
  заполнена текущими значениями, а `save()` обновляет эту же строку;
  редактировать можно только активные записи (`Progress.objects.active()`
  и `get_object_or_404()`), для остальных и несуществующих – 404;
* подписи, подсказки и виджеты заданы в `Meta` (`labels`, `help_texts`,
  `widgets`, `error_messages`); дата выводится виджетом `type="date"`.

### 6.4. Валидация

| Способ | Где | Что проверяет |
|---|---|---|
| Стандартная | поля формы | типы, обязательность, существование студента и курса, формат даты |
| Валидатор-функция | `validate_not_too_far` | дата начала не позже чем через год |
| `clean_start_date()` | `ProgressForm` | дата не в прошлом (для новой записи или при изменении даты) |
| `clean()` | `ProgressForm` | у студента нет другой активной записи по этому курсу |
| Ограничение БД | `UniqueConstraint(..., condition=Q(status="active"))` | то же правило на уровне базы |

Проверка занятости: `Progress.objects.active().filter(user=..., course=...)`
с `.exists()`; при редактировании сама запись исключается через
`.exclude(pk=self.instance.pk)`, иначе она конфликтовала бы с собой.
Прекращённые и завершённые записи курс не блокируют. `ValidationError`
из `clean_<поле>()` относится к полю, из `clean()` – ко всей форме
(`form.non_field_errors`); шаблон `includes/form_field.html` выводит подпись,
подсказку и ошибки поля, `progress_form.html` – общие ошибки.

### 6.5. Прекращение записи

`/progress/<id>/drop/` принимает только POST (`@require_POST`): GET даёт
405 и ничего не меняет. Представление находит активную запись, вызывает
`progress.drop()` (меняет статус на «Прекращено») и возвращает к списку.
Запись и отметки не удаляются, чтобы сохранить историю, а курс снова
становится доступным студенту. Все формы содержат `{% csrf_token %}`;
POST без токена получает 403. В списке и карточке кнопка «Прекратить»
показывается только для активных записей.

### 6.6. Изображение курса

* `Course.image` – `ImageField(upload_to="courses/", blank=True, null=True)`,
  нужна библиотека Pillow; миграция `catalog/0005_course_image.py`;
* `MEDIA_URL = "/media/"`, `MEDIA_ROOT = BASE_DIR / "media"`, раздача файлов
  при `DEBUG` – в `tracker/urls.py`;
* `/courses/<slug>/image/`: форма с `enctype="multipart/form-data"`, в
  представлении `CourseImageForm(request.POST, request.FILES, instance=course)`;
* `CourseImageForm.clean_image()` ограничивает размер (2 МБ) и формат
  (JPEG, PNG, WebP); при замене или очистке старый файл удаляется;
* изображение показывается на странице курса через `course.image.url`;
  загрузить файл можно и в админ-панели (`ImageField` даёт поле выбора
  файла в карточке курса).

### 6.7. Изменения модели Progress

`Progress.start_date` (дата начала, по умолчанию сегодня) добавлена тремя
миграциями: `0004` (поле без обязательности), `0005` (заполнение датой
создания записи, миграция данных), `0006` (обязательное поле и замена
безусловного `UniqueConstraint(user, course)` на условное для активных
записей). Выбор записи для отметки темы – `Progress.objects.current_for()`.
`ProgressQuerySet.started_on(day)` теперь фильтрует по дате начала.

## 7. Предыдущая реализация на SQL (ПР7)

Файлы `sql/schema.sql`, `sql/queries.sql`, `db/database.py`,
`db/queries.py`, `db/import_json.py` остаются в проекте как предыдущая
реализация предметной области (по требованию методических указаний ПР9).
Представления их больше не используют. Исходная база ПР7 –
`data/tracker.sqlite` – служит источником данных для переноса в ORM, а
тесты `tests/test_db.py` проверяют SQL-слой на отдельной временной базе.

## 8. Веб-интерфейс

Каждая view-функция получает данные через ORM, собирает словарь контекста и
вызывает `render()`. HTML в Python-коде не формируется:

```text
SQLite → ORM → view → контекст → шаблон Django → HTML
```

| Адрес | View | Шаблон |
|---|---|---|
| `/` | `homepage.views.index()` | `homepage/index.html` |
| `/courses/` (параметр `q`) | `catalog.views.course_list()` | `catalog/course_list.html` |
| `/courses/available/` | `catalog.views.available_courses()` | `catalog/available.html` |
| `/courses/<slug:slug>/` | `catalog.views.course_detail()` | `catalog/course_detail.html` |
| `/courses/<slug:slug>/themes/<int:theme_id>/` | `catalog.views.theme_detail()` | `catalog/theme_detail.html` |
| `/courses/<slug:slug>/themes/<int:theme_id>/complete/` | `catalog.views.theme_complete()` (только POST) | – (редирект) |
| `/progress/` | `progress.views.progress_list()` | `progress/progress_list.html` |
| `/progress/create/` | `progress.views.progress_create()` (GET и POST) | `progress/progress_form.html` |
| `/progress/<int:progress_id>/edit/` | `progress.views.progress_edit()` (GET и POST) | `progress/progress_form.html` |
| `/progress/<int:progress_id>/drop/` | `progress.views.progress_drop()` (только POST) | – (редирект) |
| `/courses/<slug:slug>/image/` | `catalog.views.course_image()` (GET и POST) | `catalog/course_image_form.html` |
| `/progress/statistics/` | `progress.views.statistics()` | `progress/statistics.html` |
| `/progress/<int:progress_id>/` | `progress.views.progress_detail()` | `progress/progress_detail.html` |
| `/login/`, `/logout/`, `/my/` | `accounts.views` | `accounts/login.html`, `accounts/my_courses.html` |

В адресе тем `theme_id` – номер темы внутри курса (`Theme.number`), а не
ключ строки таблицы.

Список прогресса `/progress/` принимает параметры: `q` (поиск по студенту
или курсу), `student`, `course`, `start_date` (дата начала), `status`
(`all`, `active`, `completed`, `dropped`), `sort` (`id`, `student`, `course`, `percent`,
`percent_asc`), `per_page` (2, 5 или 10) и `page`. Параметры читает
форма `ProgressFilterForm` (раздел 6). Ссылки страниц строятся
тегом `{% querystring %}` и сохраняют остальные параметры. Чтобы увидеть
навигацию при малом числе записей, выберите «На странице: 2».

Если курс, тема или прогресс не найдены, `get_object_or_404()` бросает
`Http404`; страница показывает сообщение и код 404. Пустой результат – не
ошибка: выводится сообщение из `{% empty %}`.

Авторизация упрощена: на `/login/` вводится имя студента (регистр и пробелы
по краям не важны). Идентификатор хранится в сессии на подписанных cookie.
Модель `accounts.User` – не модель аутентификации Django. Для
управления данными служит `/admin/` (раздел 5.1).

## 9. Django Template Language

* базовый шаблон `templates/base.html`, включаемые шаблоны: навигация,
  карточка курса, статус темы, индикатор процента и постраничная навигация
  (`templates/includes/pagination.html`);
* вошедший студент доступен как `current_user` (контекстный процессор);
* шаблоны работают с объектами моделей (`{{ progress.user.name }}`,
  `{{ course.pk }}`) и со словарями `values()` (`{{ row.user_name }}`);
  доступ через точку одинаков;
* циклы с `{% empty %}`, фильтры `length`, `default`, `join`,
  `floatformat`, теги `{% url %}`, `{% querystring %}`, статика в
  `homepage/static/homepage/`.

## 10. Структура проекта

```text
vuz-frameworks/
├── README.md, requirements.txt, pytest.ini, pyrightconfig.json, .flake8
├── manage.py
├── main.py, courses.py, storage.py, utils.py, models/ – консоль (ПР3)
├── db.sqlite3         – база Django (создаётся, в Git не входит)
├── fixtures/tracker.json – данные для loaddata и тестов
├── sql/, db/          – SQL-слой ПР7
│   ├── inspect_source_db.py    – инспекция исходной базы (ПР9)
│   └── import_sqlite_to_orm.py – перенос данных в ORM (ПР9)
├── data/              – JSON и исходная база ПР7 (tracker.sqlite)
├── templates/         – базовый шаблон, меню, пагинация
├── tracker/           – настройки Django
├── homepage/          – главная, 404, TimeStampedModel, sqlite_like.py
├── accounts/          – модель User, вход, «Мои курсы»
├── catalog/           – модели Course и Theme, страницы курсов
├── progress/          – модели Progress и CompletedTheme, прогресс, статистика
│   (в каждом приложении: models.py, admin.py, migrations/)
│   homepage/admin.py – заголовки админ-панели, context_processors.py
└── tests/             – тесты (раздел 12)
```

Приложение для курсов названо `catalog`, а не `courses`, потому что в корне
проекта уже есть модуль `courses.py` (ПР3). Не следует путать `models.py`
приложений с пакетом `models/` (классы ПР3).

## 11. Запуск приложения

Подготовка окружения (Windows):

```text
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python db/import_sqlite_to_orm.py
python manage.py createsuperuser
python manage.py runserver
```

Загруженные изображения хранятся в каталоге `media/` (в Git он не входит,
создаётся при первой загрузке); адрес файлов – `/media/...` (раздаёт сам
Django при `DEBUG = True`).

Административная панель – `http://127.0.0.1:8000/admin/`.

Адрес: `http://127.0.0.1:8000/`. Вместо переноса из базы ПР7 можно
загрузить fixture: `python manage.py loaddata tracker.json`. Консольная
версия: `python main.py`.

## 12. Тестирование и проверка качества

```text
python manage.py check
python manage.py makemigrations --check
python manage.py showmigrations
pytest -v
flake8 . --extend-exclude=venv
autopep8 --diff -r --exclude=venv .
pyright
```

Тесты (`tests/`): `test_models.py` – поля, связи, ограничения, `on_delete`,
миграции; `test_orm_queries.py` – запросы, поиск, сортировка, агрегаты,
пагинация, неверные параметры; `test_orm_migration.py` – перенос данных,
поиск по кириллице; `test_orm_pages.py`, `test_templates.py`, `test_web.py`,
`test_login.py`, `test_themes.py` – страницы и сценарии ПР5–ПР7;
`test_pr11.py` – формы, валидация, отмена, CSRF, загрузка изображения;
`test_pr10.py` – админ-панель, статусы, slug, `GeneratedField`,
процессор, число SQL-запросов; `test_db.py` – SQL-слой ПР7; `test_courses.py` – консоль. Каждый тест
работает с тестовой базой, загруженной из `fixtures/tracker.json`, и откатывает
изменения; настоящие `db.sqlite3` и `data/tracker.sqlite` не затрагиваются.

## 13. Git

Коммиты ПР11 начинаются с метки `PR11:`:

```text
git status
git add .
git commit -m "PR11: исходное состояние проекта перед добавлением форм"   # до изменений
git commit -m "PR11: форма фильтрации списка прогресса"
git commit -m "PR11: создание и редактирование прогресса через ModelForm"
git commit -m "PR11: прекращение записи, загрузка изображения курса"
git commit -m "PR11: тесты и README"
```

Перед коммитом выполните проверки раздела 12. В Git входят файлы
миграций, но не `db.sqlite3`, `media/`, резервные копии базы и виртуальное
окружение. Коммиты ПР9 и ПР10 имели метки `PR9:` и `PR10:`.

## 14. Текущий этап разработки

В ПР9 проект переведён на Django ORM: описаны модели и связи, созданы и
применены миграции, данные перенесены из базы ПР7 без потери связей,
представления получают данные через ORM, реализованы поиск, фильтрация,
сортировка, агрегирование и постраничный вывод списка прогресса.
Страницы и пользовательские сценарии ПР5–ПР7 сохранены.

В ПР10 настроена административная панель, прогресс получил статусы
(`TextChoices`) с миграцией данных, курсы – slug и вычисляемое поле
`is_long`, добавлены контекстный процессор и Django Debug Toolbar.
Ограничения: проверка Debug Toolbar выполняется вручную в браузере;
админ-панель не заменяет бизнес-правила модели.

В ПР11 добавлены формы Django: фильтрация, создание и редактирование
записи о прогрессе с проверкой даты и занятости, прекращение записи через
POST и загрузка изображения курса. Ограничение: в проекте нет разграничения
прав – формы доступны всем посетителям, а вход по имени (без пароля)
используется только для подстановки студента.
