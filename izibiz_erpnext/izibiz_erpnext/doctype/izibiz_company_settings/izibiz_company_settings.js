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
			// trebelge's dialog; the documents are re-fetched from İzibiz (trebelge.incoming_refetch).
			frm.add_custom_button(__("Gelen e-Belgeleri Yeniden Al"), () =>
				frappe.require("/assets/trebelge/js/refetch_dialog.js", () => trebelge_refetch_dialog(frm.doc.company, "izibiz"))
			);
			// trebelge's dialog; what the company sent is taken from İzibiz and matched (trebelge.sent_fetch).
			frm.add_custom_button(__("Gönderilmiş e-Belgeleri Al ve Eşleştir"), () =>
				frappe.require("/assets/trebelge/js/sent_fetch_dialog.js", () => trebelge_sent_fetch_dialog(frm.doc.company, "izibiz"))
			);
		}
	},
});
