# vuz-frameworks – трекер прогресса обучения

## 1. Назначение

Приложение для планирования обучения и отслеживания прогресса по курсам и
темам. Консольная версия (ПР3) дополнена веб-интерфейсом на Django (ПР5),
а в ПР6 веб-интерфейс переведён на систему шаблонов Django.

Возможности:

* просмотр списка курсов и информации о конкретном курсе в браузере;
* вход за конкретного студента по имени (без пароля) и страница «Мои курсы»
  с личным прогрессом;
* просмотр темы курса с текстом и списка пользователей, прошедших тему;
* отметка темы пройденной вошедшим студентом (прогресс сохраняется в JSON);
* просмотр прогресса пользователей по курсам и детальной карточки прогресса;
* (консоль) добавление курса, отметка темы пройденной, поиск курсов,
  фильтрация и сортировка по прогрессу;
* хранение данных между запусками в JSON-файлах.

## 2. Используемые технологии

* Python 3.10+;
* Django 5.2 – веб-фреймворк;
* Django Template Language (DTL) – шаблоны страниц;
* HTML5 – разметка страниц;
* CSS3 – собственные стили проекта и Bootstrap 5.3 (через CDN);
* JavaScript – небольшое клиентское поведение;
* JSON – хранение данных;
* pytest и pytest-django – автоматизированные тесты;
* flake8, autopep8, pyright (движок Pylance) – проверка качества кода;
* Git.

## 3. Предметная область

Основные сущности:

* `User` – пользователь системы;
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

### Основные сущности

#### User

* атрибуты: `id`, `name`, `email`, `progresses`;
* методы: `add_progress()`, `get_progress()`, `__str__()`, `from_data()`,
  `to_data()`.

#### Course

* атрибуты: `id`, `name`, `themes`;
* методы: `add_theme()`, `get_theme()`, `get_theme_by_id()`,
  `calculate_progress()`, `__str__()`, `from_data()`, `to_data()`.

#### Theme

* атрибуты: `id`, `name`, `content` (текст темы, простая строка);
* методы: `__str__()`, `from_data()`, `to_data()`.

#### Progress

* атрибуты: `id`, `user`, `course`, `completed_theme_ids`;
* методы: `mark_theme_completed()`, `is_theme_completed()`,
  `calculate_percent()`, `__str__()`, `to_data()`.

Для предметной области реализованы собственные Python-классы. Django ORM и
база данных приложения пока не используются.

## 4. Веб-интерфейс

Веб-часть реализована на Django. После ПР6 HTML не формируется в
Python-коде: каждая view-функция получает данные, собирает словарь контекста
и вызывает `render()`, а HTML создаёт шаблон. Функция `page()` из ПР5
удалена.

```text
JSON → Python-объекты → view → контекст → шаблон Django → HTML → HTTP-ответ
```

Страницы:

| Адрес | View | Шаблон |
|---|---|---|
| `/` | `homepage.views.index()` | `homepage/index.html` |
| `/courses/` | `catalog.views.course_list()` | `catalog/course_list.html` |
| `/courses/<int:course_id>/` | `catalog.views.course_detail()` | `catalog/course_detail.html` |
| `/courses/<int:course_id>/themes/<int:theme_id>/` | `catalog.views.theme_detail()` | `catalog/theme_detail.html` |
| `/courses/<int:course_id>/themes/<int:theme_id>/complete/` | `catalog.views.theme_complete()` (только POST) | – (редирект) |
| `/progress/` | `progress.views.progress_list()` | `progress/progress_list.html` |
| `/progress/<int:progress_id>/` | `progress.views.progress_detail()` | `progress/progress_detail.html` |
| `/login/` | `accounts.views.login_view()` | `accounts/login.html` |
| `/logout/` | `accounts.views.logout_view()` | – (редирект) |
| `/my/` | `accounts.views.my_courses()` | `accounts/my_courses.html` |

Если курс, тема или прогресс с указанным идентификатором не найден, страница
показывает сообщение («Курс не найден», «Тема не найдена», «Прогресс не
найден») и возвращает код статуса 404. Для любых несуществующих адресов
используется собственный обработчик `handler404`
(`homepage.views.page_not_found()`, шаблон `homepage/not_found.html`).

### Вход по имени

Авторизация намеренно упрощена: на странице `/login/` вводится имя студента
из `data/users.json` (регистр и пробелы по краям не важны). Пароля нет.
Идентификатор студента хранится в сессии на подписанных cookie
(`SESSION_ENGINE = "...signed_cookies"`), поэтому база данных не нужна.
В меню вошедший студент отображается рядом со ссылкой «Выйти». В данных два
студента: «Студент» и «Анна».

Сущность `User` из ПР3 используется как студент. Встроенная модель
`django.contrib.auth.User` пока не задействована – полноценная
аутентификация будет в следующих работах.

## 5. Django Template Language

### Базовый шаблон

Общая структура страниц находится в `templates/base.html` (каталог
шаблонов уровня проекта, подключён через `DIRS` в `TEMPLATES`). Он содержит
объявление документа, кодировку, подключение Bootstrap и собственного CSS,
логотип, навигацию, основной контейнер, подвал и подключение JavaScript.

Блоки, которые переопределяют дочерние шаблоны:

```text
{% block title %}...{% endblock %}
{% block content %}...{% endblock %}
```

Дочерние шаблоны наследуют структуру через `{% extends "base.html" %}` и не
содержат ни `<head>`, ни навигации.

### Включаемые шаблоны (`include`)

| Шаблон | Где подключается |
|---|---|
| `includes/navigation.html` | `base.html` |
| `catalog/includes/course_card.html` | `catalog/course_list.html` (цикл по курсам) |
| `catalog/includes/theme_status.html` | `catalog/course_detail.html` и `progress/progress_detail.html` |
| `progress/includes/progress_bar.html` | `progress/progress_list.html`, `progress/progress_detail.html`, `accounts/my_courses.html` |

### Контекст

View-функция формирует словарь контекста и передаёт его в `render()`:

```python
context = {
    "courses": courses,
}
return render(request, "catalog/course_list.html", context)
```

В шаблоне данные доступны по имени ключа: `{% for course in courses %}`.
Вошедший студент доступен во всех шаблонах как `current_user` – его
добавляет контекстный процессор `homepage.context_processors.current_user`.

Шаблон Django не умеет вызывать методы с аргументами, поэтому признак
«тема пройдена» подготавливается во view (`homepage.data.build_theme_rows()`
возвращает список `ThemeRow(theme, completed)`), а шаблон только отображает
его. Предметная логика остаётся в Python.

### Циклы и условия

* `{% for ... %}` – перебор курсов, тем, прогресса;
* `{% empty %}` – сообщение для пустых коллекций («Курсы не найдены.»,
  «Записей о прогрессе пока нет.» и т. д.);
* `{% if %}` / `{% elif %}` / `{% else %}` – разные состояния страницы:
  гость и студент, тема пройдена и не пройдена, объект найден и не найден.

### Фильтры шаблонов

| Фильтр | Пример | Назначение |
|---|---|---|
| `length` | `{{ courses\|length }}` | количество курсов, тем, записей |
| `default` | `{{ course.name\|default:"Без названия" }}` | значение по умолчанию |
| `join` | `{{ completed_by\|join:", " }}` | список имён через запятую |
| `floatformat` | `{{ progress.calculate_percent\|floatformat:0 }}%` | процент без дробной части |

Фильтры используются только для представления данных, бизнес-логика в них
не реализуется. Фильтр `date` в проекте не нужен: в предметной области нет
полей с датами.

### Именованные URL и пространства имён

В каждом приложении задан `app_name`, а у маршрутов – `name`. Ссылки в
шаблонах формируются через `{% url %}`, жёстко заданные адреса не
используются:

```text
{% url 'homepage:index' %}                      →  /
{% url 'catalog:course_list' %}                 →  /courses/
{% url 'catalog:course_detail' course.id %}     →  /courses/1/
{% url 'catalog:theme_detail' course.id theme.id %}
{% url 'catalog:theme_complete' course.id theme.id %}
{% url 'progress:progress_list' %}              →  /progress/
{% url 'progress:progress_detail' progress.id %}
{% url 'accounts:login' %}  {% url 'accounts:logout' %}
{% url 'accounts:my_courses' %}
```

Во view-функциях используются те же имена: `redirect("accounts:login")`,
`reverse("catalog:course_list")`.

### Статические файлы

Статика проекта лежит в `homepage/static/homepage/`:

```text
css/style.css   – собственные стили (карточки курсов, статус темы, шапка)
js/main.js      – вывод текущего года в подвале
img/logo.png    – логотип
```

В шаблонах используется `{% load static %}` и `{% static '...' %}`.
Bootstrap сохранён для базовой вёрстки, собственный CSS дополняет его.
Проверка поиска файла: `python manage.py findstatic homepage/img/logo.png`.

## 6. Основные операции

### Используется в веб-интерфейсе

* просмотр списка курсов, курса и темы;
* отметка темы пройденной (`mark_theme_completed()` из ПР3);
* просмотр списка прогресса и карточки прогресса;
* расчёт процента прохождения (`Progress.calculate_percent()`).

### Доступно в консольной версии (ПР3)

Эти операции пока доступны только в консоли и появятся в вебе вместе с
формами:

* добавление курса;
* поиск курсов по названию;
* отбор курсов по минимальному прогрессу;
* сортировка курсов по прогрессу.

## 7. Хранение данных

Данные хранятся в JSON-файлах каталога `data/`:

* `data/courses.json` – курсы и темы;
* `data/users.json` – пользователи;
* `data/progress.json` – прогресс пользователей.

Формат курса в `data/courses.json` (у каждой темы есть текст `content`):

```json
{
  "1": {
    "name": "Разработка на Python",
    "themes": [
      {"id": 1, "name": "Переменные", "content": "Текст темы."}
    ]
  }
}
```

При отметке темы в вебе обновляется `data/progress.json`: для студента
создаётся запись `Progress` (если её ещё нет по этому курсу) или в неё
добавляется `id` темы в `completed_theme_ids`. Повторная отметка безопасна.

При загрузке данные преобразуются в объекты `Course`, `Theme`, `User` и
`Progress`, при сохранении – обратно в JSON. Веб-слой читает данные через
`homepage/data.py` (`load_all()`), используя функции `storage.py` из ПР3.
Переход на Django ORM и базу данных запланирован на следующие работы.

## 8. Структура проекта

```text
vuz-frameworks/
├── README.md
├── requirements.txt
├── pytest.ini
├── pyrightconfig.json
├── .flake8
├── manage.py
├── main.py          – консольное приложение (ПР3)
├── courses.py       – функции работы с курсами и прогрессом
├── storage.py       – загрузка и сохранение JSON
├── utils.py         – безопасный ввод для консоли
│
├── templates/       – шаблоны уровня проекта
│   ├── base.html
│   └── includes/
│       └── navigation.html
│
├── tracker/         – конфигурация Django-проекта
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── homepage/        – главная страница, страница 404, общая статика
│   ├── templates/homepage/
│   │   ├── index.html
│   │   └── not_found.html
│   ├── static/homepage/
│   │   ├── css/style.css
│   │   ├── js/main.js
│   │   └── img/logo.png
│   ├── context_processors.py – current_user для всех шаблонов
│   ├── data.py      – загрузка данных ПР3, студент из сессии, ThemeRow
│   ├── urls.py
│   └── views.py
├── accounts/        – вход по имени, выход, «Мои курсы»
│   ├── templates/accounts/
│   │   ├── login.html
│   │   └── my_courses.html
│   ├── urls.py
│   └── views.py
├── catalog/         – курсы и темы
│   ├── templates/catalog/
│   │   ├── course_list.html
│   │   ├── course_detail.html
│   │   ├── theme_detail.html
│   │   └── includes/
│   │       ├── course_card.html
│   │       └── theme_status.html
│   ├── urls.py
│   └── views.py
├── progress/        – прогресс пользователей
│   ├── templates/progress/
│   │   ├── progress_list.html
│   │   ├── progress_detail.html
│   │   └── includes/
│   │       └── progress_bar.html
│   ├── urls.py
│   └── views.py
│
├── models/          – классы предметной области (ПР3)
│   ├── user.py
│   ├── course.py
│   ├── theme.py
│   └── progress.py
├── data/            – JSON-хранилище
└── tests/
    ├── test_courses.py    – тесты консольной части (ПР3)
    ├── conftest.py        – тесты работают с временной копией data/
    ├── test_web.py        – тесты веб-интерфейса (ПР5)
    ├── test_login.py      – тесты входа по имени
    ├── test_themes.py     – тексты тем и отметка пройденных тем
    └── test_templates.py  – тесты шаблонов, include, url, фильтров, статики (ПР6)
```

Приложение для курсов названо `catalog`, а не `courses`, потому что в корне
проекта уже есть модуль `courses.py` (ПР3), и одноимённый пакет сломал бы
его импорт. Файлы `models.py`, `admin.py`, `tests.py` в приложениях
пока пустые – Django-модели появятся на следующих работах. Не следует
путать `models.py` приложений с пакетом `models/` (классы ПР3).

## 9. Назначение основных view-функций

| Функция | Файл | Назначение |
|---|---|---|
| `index()` | `homepage/views.py` | главная страница `/` |
| `not_found()` | `homepage/views.py` | страница с сообщением и кодом 404 (шаблон `homepage/not_found.html`) |
| `page_not_found()` | `homepage/views.py` | обработчик `handler404` |
| `login_view()` | `accounts/views.py` | вход по имени студента |
| `logout_view()` | `accounts/views.py` | выход |
| `my_courses()` | `accounts/views.py` | мои курсы и личный прогресс |
| `course_list()` | `catalog/views.py` | список курсов |
| `course_detail()` | `catalog/views.py` | страница курса |
| `theme_detail()` | `catalog/views.py` | страница темы с текстом и кнопкой отметки |
| `theme_complete()` | `catalog/views.py` | POST: отметить тему пройденной |
| `progress_list()` | `progress/views.py` | список прогресса |
| `progress_detail()` | `progress/views.py` | карточка прогресса |

Функции поиска по идентификатору для страниц: `find_course_by_id()`,
`find_progress_by_id()`, `find_user_by_id()`, `find_user_by_name()`
(`courses.py`) и `Course.get_theme_by_id()`.

## 10. Запуск приложения

Подготовка окружения (Windows):

```text
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
```

Веб-версия (Django):

```text
python manage.py runserver
```

После запуска открыть в браузере `http://127.0.0.1:8000/`.

Консольная версия (сохранена):

```text
python main.py
```

## 11. Тестирование

```text
pytest -v
```

## 12. Проверка качества кода

```text
python manage.py check
flake8 . --extend-exclude=venv
autopep8 --diff -r --exclude=venv .
pyright
```

Для `pyright` и Pylance в `requirements.txt` подключён `django-stubs`,
в `pyrightconfig.json` указано окружение `venv`.

## 13. Git

Коммиты, относящиеся к ПР6, начинаются с метки `PR6:`, например:

```text
git add .
git commit -m "PR6: add Django templates and static files"
```

## 14. Текущее состояние и план развития

Реализовано (ПР5–ПР6):

* Django-проект `tracker` и четыре приложения (`homepage`, `accounts`,
  `catalog`, `progress`);
* вход по имени студента и страница «Мои курсы»;
* тексты тем и отметка тем пройденными через веб;
* маршрутизация URL двух уровней, динамические адреса с `<int:...>`;
* шаблоны Django: базовый шаблон `base.html`, наследование, блоки,
  включаемые шаблоны, передача данных через контекст, циклы, условия,
  обработка пустых коллекций;
* именованные URL и пространства имён приложений;
* фильтры шаблонов (`length`, `default`, `join`, `floatformat`);
* статические файлы: собственные CSS, JavaScript и логотип;
* отображение данных всех четырёх сущностей (`Course`, `Theme`, `User`,
  `Progress`) из JSON-хранилища ПР3;
* навигация между страницами и собственная страница 404.

Формы Django, модели Django ORM и работа с базой данных в текущей версии
проекта не реализованы: данные по-прежнему хранятся в JSON.

Планируется:

* настоящая аутентификация (пароли, `django.contrib.auth`) вместо входа по
  имени;
* перенос сущностей в Django ORM и подключение базы данных;
* формы и отложенная логика ПР3 (добавление курса, отметка темы);
* API, контейнеризация, CI/CD.
