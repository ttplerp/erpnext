// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on("Deployment Settings", {
	refresh(frm) {
		// The Workflow tab is read live, so a change to an approval workflow shows here straight away
		frappe
			.xcall("erpnext.training_and_skilling.doctype.deployment_settings.deployment_settings.get_deployment_workflows")
			.then((stages) => frm.get_field("workflow_html").$wrapper.html(render(stages || [])));

		function render(stages) {
			const esc = frappe.utils.escape_html;
			const docstatus = { 0: __("Draft"), 1: __("Submitted"), 2: __("Cancelled") };
			const can_open_workflow = frappe.model.can_read("Workflow");
			const workflow_label = (wf) =>
				can_open_workflow
					? `<a href="/app/workflow/${encodeURIComponent(wf.name)}">${esc(wf.name)}</a>`
					: esc(wf.name);

			// 1. the stages in order, with the approval workflow each one has
			let html = `<p class="text-muted">${__("A deployment goes through these documents in order (Desuup Management → Deployment Management).")}</p>
				<table class="table table-bordered">
				<thead><tr><th style="width:4%">#</th><th style="width:22%">${__("Document")}</th><th>${__("What happens")}</th><th style="width:22%">${__("Approval workflow")}</th></tr></thead><tbody>`;
			stages.forEach((s, i) => {
				html += `<tr><td>${i + 1}</td>
					<td><a href="/app/${frappe.router.slug(s.doctype)}">${esc(__(s.doctype))}</a></td>
					<td>${esc(s.description)}</td>
					<td>${s.workflow ? workflow_label(s.workflow) : `<span class="text-muted">${__("None: submitted directly")}</span>`}</td></tr>`;
			});
			html += `</tbody></table>`;

			// 2. the steps of each approval workflow
			stages
				.filter((s) => s.workflow)
				.forEach((s) => {
					const wf = s.workflow;
					html += `<h5 style="margin-top:24px">${esc(__(s.doctype))}: ${workflow_label(wf)}</h5>
						<table class="table table-bordered">
						<thead><tr><th>${__("From state")}</th><th>${__("Action")}</th><th>${__("Done by role")}</th><th>${__("To state")}</th></tr></thead><tbody>`;
					wf.transitions.forEach((t) => {
						html += `<tr><td>${esc(t.state)}</td>
							<td><b>${esc(t.action)}</b>${t.condition ? `<div class="text-muted small">${__("Only if")}: ${esc(t.condition)}</div>` : ""}</td>
							<td>${esc(t.allowed)}</td><td>${esc(t.next_state)}</td></tr>`;
					});
					html += `</tbody></table>
						<p class="text-muted small">${__("States")}: ${wf.states
							.map((st) => `${esc(st.state)} (${docstatus[st.docstatus] || ""}${st.edit_by ? ", " + __("edited by") + " " + esc(st.edit_by) : ""})`)
							.join(" · ")}</p>`;
				});
			return html;
		}
	}
});
