app_name = "izibiz_erpnext"
app_title = "Izibiz ERPNext"
app_publisher = "Framras AS"
app_description = "Türkiye e-Fatura, e-Arşiv ve e-İrsaliye entegrasyonu (entegratörden bağımsız; ilk adaptör İzibiz)"
app_email = "bilgi@framras.com.tr"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext", "trebelge", "trtaxoffices"]

# trebelge's integrator facade: chosen on TR GIB eBelge Company Settings → Entegratör.
trebelge_integrators = {"izibiz": "izibiz_erpnext.integrator.Izibiz"}

# Data work after an update, on trebelge's background runner (never during migrate): the old İzibiz
# e-Belge records go, one per commit (izibiz_erpnext.legacy).
trebelge_background_works = {
	"izibiz_remove_legacy": "izibiz_erpnext.legacy.remove_next",
	"izibiz_remove_legacy_fields": "izibiz_erpnext.legacy.remove_fields",
}

standard_help_items = [
	{"item_label": "İzibiz Kılavuzu", "item_type": "Route", "route": "/kilavuz/izibiz", "is_standard": 1},
]

scheduler_events = {
	"cron": {
		"*/30 * * * *": [
			"izibiz_erpnext.receiving.fetch_all",
			"izibiz_erpnext.despatch_receiving.fetch_all",
			"izibiz_erpnext.receipt_receiving.fetch_all",
		],
		"15 02 * * *": [
			"izibiz_erpnext.ebelge_users.update_all",
		],
	},
}

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "izibiz_erpnext",
# 		"logo": "/assets/izibiz_erpnext/logo.png",
# 		"title": "Izibiz ERPNext",
# 		"route": "/izibiz_erpnext",
# 		"has_permission": "izibiz_erpnext.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `izibiz_erpnext/dock/izibiz_erpnext/izibiz_erpnext.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/izibiz_erpnext/css/izibiz_erpnext.css"
# app_include_js = "/assets/izibiz_erpnext/js/izibiz_erpnext.js"

# include js, css files in header of web template
# web_include_css = "/assets/izibiz_erpnext/css/izibiz_erpnext.css"
# web_include_js = "/assets/izibiz_erpnext/js/izibiz_erpnext.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "izibiz_erpnext/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "izibiz_erpnext/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "izibiz_erpnext.utils.jinja_methods",
# 	"filters": "izibiz_erpnext.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "izibiz_erpnext.install.before_install"
# after_install = "izibiz_erpnext.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "izibiz_erpnext.uninstall.before_uninstall"
# after_uninstall = "izibiz_erpnext.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "izibiz_erpnext.utils.before_app_install"
# after_app_install = "izibiz_erpnext.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "izibiz_erpnext.utils.before_app_uninstall"
# after_app_uninstall = "izibiz_erpnext.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "izibiz_erpnext.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "izibiz_erpnext.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "izibiz_erpnext.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["izibiz_erpnext.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"izibiz_erpnext.tasks.all"
# 	],
# 	"daily": [
# 		"izibiz_erpnext.tasks.daily"
# 	],
# 	"hourly": [
# 		"izibiz_erpnext.tasks.hourly"
# 	],
# 	"weekly": [
# 		"izibiz_erpnext.tasks.weekly"
# 	],
# 	"monthly": [
# 		"izibiz_erpnext.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "izibiz_erpnext.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "izibiz_erpnext.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "izibiz_erpnext.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "izibiz_erpnext.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["izibiz_erpnext.utils.before_request"]
# after_request = ["izibiz_erpnext.utils.after_request"]

# Job Events
# ----------
# before_job = ["izibiz_erpnext.utils.before_job"]
# after_job = ["izibiz_erpnext.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"izibiz_erpnext.auth.validate"
# ]

# on_social_login = "izibiz_erpnext.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

