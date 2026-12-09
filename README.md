### Izibiz ERPNext

Türkiye e-Fatura, e-Arşiv ve e-İrsaliye entegrasyonu (entegratörden bağımsız; ilk adaptör İzibiz)

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench install-app izibiz_erpnext
```

### User manual

In ERPNext under Help → İzibiz Kılavuzu; source: [izibiz.md](izibiz_erpnext/www/kilavuz/izibiz.md).

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/izibiz_erpnext
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
