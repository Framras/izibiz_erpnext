// Copyright (c) 2026, Framras AS and contributors
// For license information, please see license.txt

frappe.ui.form.on("Izibiz Company Settings", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frm.add_custom_button(__("Bağlantıyı Test Et"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Önce değişiklikleri kaydedin."));
				return;
			}
			frappe
				.xcall(
					"izibiz_erpnext.izibiz_erpnext.doctype.izibiz_company_settings.izibiz_company_settings.test_connection",
					{ company: frm.doc.company }
				)
				.then((r) => {
					frappe.msgprint({
						title: __("İzibiz"),
						indicator: "green",
						message: __("Bağlantı başarılı. Oturum geçerlilik süresi: {0}", [
							frappe.datetime.str_to_user(r.valid_until),
						]),
					});
				});
		});
		if (frm.doc.enabled) {
			frm.add_custom_button(__("e-Belge Kullanıcılarını Güncelle"), () => {
				frappe
					.xcall("izibiz_erpnext.ebelge_users.update_now", { company: frm.doc.company })
					.then(() =>
						frappe.show_alert({
							message: __("Müşteri ve tedarikçilerin e-Fatura / e-İrsaliye kullanıcı bilgisi güncelleniyor."),
							indicator: "blue",
						})
					);
			});
		}
	},
});
