import logging
import threading
import requests
from requests.adapters import HTTPAdapter
from typing import Dict, Any, List, Optional
import uuid

logger = logging.getLogger("pharmacy.api_client")


class APIClient:
    """
    Dedicated HTTP client for the CustomTkinter desktop interface.
    Uses thread-local keep-alive requests.Session pooling so concurrent
    background workers reuse TCP sockets safely without blocking UI.
    """
    def __init__(self, base_url: str = "http://127.0.0.1:8000", timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.auth_token: Optional[str] = None
        self.current_user: Optional[Dict[str, Any]] = None
        self._local = threading.local()

    def _session(self) -> requests.Session:
        sess = getattr(self._local, "session", None)
        if sess is None:
            sess = requests.Session()
            adapter = HTTPAdapter(pool_connections=8, pool_maxsize=16)
            sess.mount("http://", adapter)
            sess.mount("https://", adapter)
            self._local.session = sess
        return sess

    def set_auth_token(self, token: Optional[str]):
        self.auth_token = token

    def _headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _handle_response(self, response: requests.Response) -> Any:
        if response.status_code in (200, 201):
            return response.json()
        elif response.status_code == 204:
            return True
        else:
            try:
                error_detail = response.json().get("detail", response.text)
            except Exception:
                error_detail = response.text
            raise RuntimeError(f"API Error ({response.status_code}): {error_detail}")

    # Health & System
    def get_health(self) -> Dict[str, Any]:
        url = f"{self.base_url}/health"
        try:
            response = self._session().get(url, headers=self._headers(), timeout=min(self.timeout, 3.0))
            if response.status_code in (200, 503):
                return response.json()
            return {"status": "error", "api_service": "unreachable", "database": {"database_connected": False}}
        except Exception as exc:
            return {"status": "error", "api_service": "offline", "database": {"database_connected": False, "message": str(exc)}}

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/dashboard/metrics"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Categories
    def list_categories(self, skip: int = 0, limit: int = 1000) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/categories?skip={skip}&limit={limit}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_category(self, name: str, description: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/categories"
        payload = {"name": name, "description": description}
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_category(self, category_id: str, name: str, description: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/categories/{category_id}"
        payload = {"name": name, "description": description}
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_category(self, category_id: str) -> bool:
        url = f"{self.base_url}/api/v1/categories/{category_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Medicines
    def list_medicines(
        self,
        search: Optional[str] = None,
        category_id: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 500
    ) -> List[Dict[str, Any]]:
        params = [f"skip={skip}", f"limit={limit}"]
        if search:
            params.append(f"search={requests.utils.quote(search)}")
        if category_id:
            params.append(f"category_id={category_id}")
        if is_active is not None:
            params.append(f"is_active={'true' if is_active else 'false'}")

        query_str = "&".join(params)
        url = f"{self.base_url}/api/v1/medicines?{query_str}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_medicine(self, medicine_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/{medicine_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_medicine_alternatives(self, medicine_id: str) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/medicines/{medicine_id}/alternatives"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_medicine(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_medicine(self, medicine_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/{medicine_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def deactivate_medicine(self, medicine_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/{medicine_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_medicine(self, medicine_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/{medicine_id}/hard"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def bulk_import_medicines(self, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/bulk-import"
        res = self._session().post(url, json={"rows": rows}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def export_medicines_csv(self) -> str:
        url = f"{self.base_url}/api/v1/medicines/export-csv"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        if res.status_code >= 400:
            self._handle_response(res)
        return res.text

    # Batches (Inventory)
    def list_batches(
        self,
        medicine_id: Optional[str] = None,
        active_only: bool = True,
        sort_by: Optional[str] = None,
        alert_type: Optional[str] = None,
        category_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        params = [f"active_only={'true' if active_only else 'false'}"]
        if medicine_id:
            params.append(f"medicine_id={medicine_id}")
        if sort_by:
            params.append(f"sort_by={requests.utils.quote(sort_by)}")
        if alert_type:
            params.append(f"alert_type={requests.utils.quote(alert_type)}")
        if category_name:
            params.append(f"category_name={requests.utils.quote(category_name)}")
        url = f"{self.base_url}/api/v1/batches?{'&'.join(params)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_inventory_alerts(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/batches/alerts"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_inventory_register(
        self,
        sort_by: Optional[str] = None,
        alert_type: Optional[str] = None,
        category_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        params = []
        if sort_by:
            params.append(f"sort_by={requests.utils.quote(sort_by)}")
        if alert_type:
            params.append(f"alert_type={requests.utils.quote(alert_type)}")
        if category_name:
            params.append(f"category_name={requests.utils.quote(category_name)}")
        url = f"{self.base_url}/api/v1/batches/register"
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def add_stock(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/batches/add-stock"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reduce_stock(self, batch_id: str, quantity_to_reduce: int, reason: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/batches/reduce-stock"
        res = self._session().post(
            url,
            json={"batch_id": batch_id, "quantity_to_reduce": quantity_to_reduce, "reason": reason},
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    def create_batch(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/batches"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_expiring_soon(self, days: int = 30) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/batches/expiring-soon?days={days}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Point of Sale & Dispensing Billing
    def create_sale(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_sales(self, limit: int = 1000, offset: int = 0, search: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/sales?limit={limit}&offset={offset}"
        if search:
            url += f"&search={requests.utils.quote(search)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_sale(self, sale_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/{sale_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_sale_by_invoice(self, invoice_number: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/invoice/{invoice_number}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_today_sales_summary(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/summary/today"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_next_invoice_number(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/next-invoice-number"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_available_batches_for_sale(self, medicine_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/sales/batches/available"
        if medicine_id:
            url += f"?medicine_id={medicine_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def return_sale(
        self,
        sale_id: str,
        reason: str = "Customer Return",
        refund_method: str = "Cash",
        items: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/{sale_id}/return"
        payload: Dict[str, Any] = {"reason": reason, "refund_method": refund_method}
        if items is not None:
            payload["items"] = items
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_quarantined_returns(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/sales/returns/quarantine"
        if status_filter:
            url += f"?status_filter={requests.utils.quote(status_filter)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def inspect_returned_item(
        self,
        return_item_id: str,
        decision: str,
        notes: str = "Inspected package seal and expiry",
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/returns/{return_item_id}/inspect"
        res = self._session().post(
            url,
            json={"decision": decision, "notes": notes},
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    # Auth & Users
    def login(self, username: str, password: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/login"
        res = self._session().post(url, json={"username": username, "password": password}, headers=self._headers(), timeout=self.timeout)
        data = self._handle_response(res)
        if isinstance(data, dict):
            token = data.get("access_token")
            if token:
                self.set_auth_token(token)
            user_obj = data.get("user", data)
            self.current_user = user_obj
            return user_obj
        return data

    def logout(self) -> None:
        if self.auth_token:
            try:
                url = f"{self.base_url}/api/v1/auth/logout"
                self._session().post(url, headers=self._headers(), timeout=self.timeout)
            except Exception:
                pass
        self.auth_token = None
        self.current_user = None

    def get_me(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/me"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_roles(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/auth/roles"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_users(self, pharmacy_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/auth/users"
        if pharmacy_id:
            url += f"?pharmacy_id={pharmacy_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_user(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/users"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_user(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/users/{user_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_user(self, user_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/users/{user_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def toggle_user_active(self, user_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/users/{user_id}/toggle-active"
        res = self._session().put(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reset_user_password(self, user_id: str, new_password: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/users/{user_id}/reset-password"
        res = self._session().post(url, json={"new_password": new_password}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def change_my_password(self, current_password: str, new_password: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/auth/change-password"
        res = self._session().post(
            url,
            json={"current_password": current_password, "new_password": new_password},
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    def list_auth_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/auth/audit-logs?limit={limit}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Suppliers
    def list_suppliers(self, search: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/suppliers"
        if search:
            url += f"?search={requests.utils.quote(search)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_supplier(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/suppliers"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_supplier(self, supplier_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/suppliers/{supplier_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_supplier(self, supplier_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/suppliers/{supplier_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_supplier_ledger(self, supplier_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/suppliers/{supplier_id}/ledger"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Customers
    def list_customers(self, search: Optional[str] = None, include_inactive: bool = False) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customers"
        params = []
        if search:
            params.append(f"search={requests.utils.quote(search)}")
        if include_inactive:
            params.append("include_inactive=true")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_patient_profile(self, customer_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}/profile"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_customer(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_customer(self, customer_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def archive_customer(self, customer_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}/archive"
        res = self._session().patch(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_customer(self, customer_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Purchases
    def list_purchases(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchases"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_purchase(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchases"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def record_purchase_payment(self, purchase_id: str, amount: float) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchases/{purchase_id}/payment"
        res = self._session().post(url, json={"amount": amount}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Prescriptions
    def list_prescriptions(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/prescriptions"
        if customer_id:
            url += f"?customer_id={customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_prescription(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/prescriptions"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_prescription(self, prescription_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/prescriptions/{prescription_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Reports, Settings & Backup
    def get_sales_report(self, days: int = 30) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/sales-summary?days={days}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_inventory_valuation(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/inventory-valuation"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def export_sales_csv(self, days: int = 30) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/export-sales-csv?days={days}"
        res = self._session().post(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_backup(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/backup"
        res = self._session().post(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_backups(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/reports/backups"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def restore_backup(self, filename: str, apply_restore: bool = False) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/restore"
        res = self._session().post(
            url,
            json={"filename": filename, "apply_restore": apply_restore},
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    def get_cash_closing_summary(self, target_date: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/cash-closing"
        if target_date:
            url += f"?target_date={target_date}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_store_settings(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/settings"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_store_settings(self, settings_dict: Dict[str, str]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/settings"
        res = self._session().post(url, json={"settings": settings_dict}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # TQM Quality Management
    def list_tqm_records(self, category: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/tqm/records"
        params = []
        if category:
            params.append(f"category={requests.utils.quote(category)}")
        if status:
            params.append(f"status={requests.utils.quote(status)}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_tqm_record(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/records"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_tqm_record(self, record_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/records/{record_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_tqm_record(self, record_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/records/{record_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_tqm_kpis(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/kpis"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # Policies & SOPs
    def list_policies(self, search: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/policies"
        params = []
        if search:
            params.append(f"search={requests.utils.quote(search)}")
        if category:
            params.append(f"category={requests.utils.quote(category)}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_policy(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/policies"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_policy(self, policy_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/policies/{policy_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_policy(self, policy_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/policies/{policy_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 1. Super Admin Panel Client =================
    def get_super_admin_dashboard(self, date_range: str = "all_time") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/dashboard?date_range={requests.utils.quote(date_range)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_super_admin_analytics(self, date_range: str = "all_time") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/analytics?date_range={requests.utils.quote(date_range)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_platform_fees(
        self,
        date_range: str = "all_time",
        status: Optional[str] = None,
        fee_type: Optional[str] = None,
        pharmacy_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        params = [f"date_range={requests.utils.quote(date_range)}"]
        if status and status != "All":
            params.append(f"status={requests.utils.quote(status)}")
        if fee_type and fee_type != "All":
            params.append(f"fee_type={requests.utils.quote(fee_type)}")
        if pharmacy_id:
            params.append(f"pharmacy_id={requests.utils.quote(pharmacy_id)}")
        url = f"{self.base_url}/api/v1/super-admin/platform-fees?{'&'.join(params)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def record_platform_fee(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/platform-fees"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_platform_fee_status(self, fee_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/platform-fees/{fee_id}/status"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_pharmacies(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/super-admin/pharmacies"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def register_pharmacy(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/pharmacies"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def toggle_pharmacy_status(self, pharmacy_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/pharmacies/{pharmacy_id}/toggle-status"
        res = self._session().put(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def set_pharmacy_status(self, pharmacy_id: str, status: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/pharmacies/{pharmacy_id}/status"
        res = self._session().put(url, json={"status": status}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_subscriptions(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/super-admin/subscriptions"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_subscription(self, subscription_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/subscriptions/{subscription_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_global_settings(self) -> Dict[str, str]:
        url = f"{self.base_url}/api/v1/super-admin/settings"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_global_settings(self, settings_dict: Dict[str, str]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/settings"
        res = self._session().post(url, json={"settings": settings_dict}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_support_tickets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/super-admin/support-tickets"
        if status and status != "All":
            url += f"?status={status}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reply_support_ticket(self, ticket_id: str, response: str, status: str = "Resolved") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/super-admin/support-tickets/{ticket_id}/reply"
        res = self._session().put(url, json={"response": response, "status": status}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_super_admin_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/super-admin/audit-logs?limit={limit}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 2. Pharmacy Owner Panel Client =================
    def get_owner_dashboard(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/dashboard"
        if pharmacy_id:
            url += f"?pharmacy_id={pharmacy_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_employee_activity(self, limit: int = 50) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/owner/employee-activity?limit={limit}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_expenses(self, pharmacy_id: Optional[str] = None, category: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/owner/expenses"
        params = []
        if pharmacy_id:
            params.append(f"pharmacy_id={pharmacy_id}")
        if category and category != "All":
            params.append(f"category={category}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def add_expense(self, category: str, amount: float, description: str, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/expenses"
        payload = {"category": category, "amount": amount, "description": description, "pharmacy_id": pharmacy_id}
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def delete_expense(self, expense_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/expenses/{expense_id}"
        res = self._session().delete(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_profit_and_loss(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/profit-loss"
        if pharmacy_id:
            url += f"?pharmacy_id={pharmacy_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_pharmacy_profile(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/profile"
        if pharmacy_id:
            url += f"?pharmacy_id={pharmacy_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_pharmacy_profile(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/owner/profile"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 3. Pharmacist Panel Client =================
    def get_pharmacist_dashboard(self, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/dashboard"
        if pharmacy_id:
            url += f"?pharmacy_id={pharmacy_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_pharmacist_prescriptions(self, pharmacy_id: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/pharmacist/prescriptions"
        params = []
        if pharmacy_id:
            params.append(f"pharmacy_id={pharmacy_id}")
        if status and status != "All":
            params.append(f"status={status}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def verify_prescription(
        self,
        prescription_id: str,
        dispensing_notes: str,
        override_clinical: bool = False,
        override_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/prescriptions/{prescription_id}/verify"
        payload = {
            "dispensing_notes": dispensing_notes,
            "override_clinical": override_clinical,
            "override_reason": override_reason,
        }
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def check_prescription_clinical_safety(self, prescription_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/prescriptions/{prescription_id}/clinical-check"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def run_clinical_check(
        self,
        *,
        customer_id: Optional[str] = None,
        medicine_ids: Optional[List[str]] = None,
        medicine_names: Optional[List[str]] = None,
        prescription_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/clinical-check"
        payload = {
            "customer_id": customer_id,
            "medicine_ids": medicine_ids or [],
            "medicine_names": medicine_names or [],
            "prescription_id": prescription_id,
        }
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_drug_interactions(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/pharmacist/interactions"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_clinical_safety_logs(self, customer_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/pharmacist/clinical-logs?limit={limit}"
        if customer_id:
            url += f"&customer_id={customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reject_prescription(self, prescription_id: str, reason: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/prescriptions/{prescription_id}/reject"
        res = self._session().post(url, json={"reason": reason}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def dispense_prescription(self, prescription_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/pharmacist/prescriptions/{prescription_id}/dispense"
        res = self._session().post(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_patient_medication_history(self, customer_id: str) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/pharmacist/patient-history/{customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 4 & 5. Purchase Orders & Inventory =================
    def get_inventory_manager_dashboard(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/inventory/dashboard"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_cashier_dashboard(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/cashier/dashboard"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_purchase_orders(self, pharmacy_id: Optional[str] = None, supplier_id: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchase-orders"
        params = []
        if pharmacy_id:
            params.append(f"pharmacy_id={pharmacy_id}")
        if supplier_id:
            params.append(f"supplier_id={supplier_id}")
        if status and status != "All":
            params.append(f"status={status}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_purchase_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_purchase_order_details(self, po_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/{po_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def receive_purchase_order_goods(self, po_id: str, batches: List[Dict[str, Any]]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/{po_id}/receive"
        res = self._session().post(url, json={"batches": batches}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def adjust_inventory_stock(self, batch_id: str, new_quantity: int, reason: str, pharmacy_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/inventory/adjust"
        payload = {"batch_id": batch_id, "new_quantity": new_quantity, "reason": reason, "pharmacy_id": pharmacy_id}
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_stock_movements(self, pharmacy_id: Optional[str] = None, batch_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchase-orders/inventory/movements"
        params = []
        if pharmacy_id:
            params.append(f"pharmacy_id={pharmacy_id}")
        if batch_id:
            params.append(f"batch_id={batch_id}")
        if params:
            url += "?" + "&".join(params)
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 6. Supplier Portal Client =================
    def get_supplier_portal_dashboard(self, supplier_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/supplier-portal/dashboard"
        if supplier_id:
            url += f"?supplier_id={supplier_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_supplier_portal_orders(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/supplier-portal/orders"
        if supplier_id:
            url += f"?supplier_id={supplier_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def respond_supplier_order(self, po_id: str, status: str, quotation_notes: str = "") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/supplier-portal/orders/{po_id}/respond"
        res = self._session().post(url, json={"status": status, "quotation_notes": quotation_notes}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_supplier_catalog(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/supplier-portal/catalog"
        if supplier_id:
            url += f"?supplier_id={supplier_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_supplier_payment_ledger(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/supplier-portal/payments"
        if supplier_id:
            url += f"?supplier_id={supplier_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 7. Customer / Patient Portal Client =================
    def list_active_pharmacies_public(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/pharmacies-public"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def register_patient_account(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/register"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_customer_dashboard(self, customer_id: Optional[str] = None) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/dashboard"
        if customer_id:
            url += f"?customer_id={customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_customer_profile(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/profile"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_customer_profile(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/profile"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_customer_catalog(self, search: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/catalog"
        if search:
            url += f"?search={requests.utils.quote(search)}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def upload_patient_prescription(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/prescriptions"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_my_prescriptions(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/prescriptions"
        if customer_id:
            url += f"?customer_id={customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_my_orders(self, customer_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/orders"
        if customer_id:
            url += f"?customer_id={customer_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_my_invoice_detail(self, sale_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/orders/{sale_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def submit_customer_support_ticket(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/support"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_my_messages(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/messages"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_my_unread_messages_count(self) -> int:
        url = f"{self.base_url}/api/v1/customer-portal/messages/unread-count"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return int((self._handle_response(res) or {}).get("unread_count", 0))

    def send_message_to_pharmacy(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/messages"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reply_my_message(self, ticket_id: str, message: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/messages/{ticket_id}/reply"
        res = self._session().post(url, json={"message": message}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def mark_my_message_read(self, ticket_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/messages/{ticket_id}/read"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_pharmacy_messages(self, status: Optional[str] = None, unread_only: bool = False) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/messages"
        params: Dict[str, Any] = {}
        if status and status != "All":
            params["status"] = status
        if unread_only:
            params["unread_only"] = "true"
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_pharmacy_unread_messages_count(self) -> int:
        url = f"{self.base_url}/api/v1/messages/unread-count"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return int((self._handle_response(res) or {}).get("unread_count", 0))

    def mark_pharmacy_message_read(self, ticket_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/messages/{ticket_id}/read"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reply_pharmacy_message(self, ticket_id: str, reply: str, status: str = "Answered") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/messages/{ticket_id}/reply"
        res = self._session().post(url, json={"reply": reply, "status": status}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_my_deliveries(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/deliveries"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def track_my_order_delivery(self, sale_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/orders/{sale_id}/delivery"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def resend_my_delivery_otp(self, delivery_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/deliveries/{delivery_id}/resend-otp"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ================= 8. Outbound Patient Delivery =================
    def list_deliveries(
        self,
        status: Optional[str] = None,
        courier_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/deliveries"
        params = {}
        if status and status != "All":
            params["status"] = status
        if courier_id:
            params["courier_id"] = courier_id
        if date_from:
            params["date_from"] = date_from
        if date_to:
            params["date_to"] = date_to
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_delivery_couriers(self, include_inactive: bool = False) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/deliveries/couriers"
        params = {"include_inactive": "true"} if include_inactive else {}
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_delivery_report(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/reports/summary"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_eligible_delivery_sales(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/deliveries/eligible-sales"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_delivery_bill_preview(self, sale_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/bill-preview/{sale_id}"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_delivery_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_delivery(self, delivery_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}"
        res = self._session().put(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def assign_delivery_courier(self, delivery_id: str, courier_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}/assign"
        res = self._session().post(url, json={"courier_id": courier_id}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def update_delivery_status(
        self,
        delivery_id: str,
        *,
        status: str,
        cold_chain_checked: bool = False,
        failure_reason: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}/status"
        res = self._session().post(
            url,
            json={
                "status": status,
                "cold_chain_checked": cold_chain_checked,
                "failure_reason": failure_reason,
                "notes": notes,
            },
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    def verify_delivery_otp(
        self,
        delivery_id: str,
        *,
        otp_code: str,
        delivered_to_name: Optional[str] = None,
        cold_chain_handover_checked: bool = False,
        cod_collected_amount: Optional[float] = None,
        proof_of_delivery_notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}/verify-otp"
        res = self._session().post(
            url,
            json={
                "otp_code": otp_code,
                "delivered_to_name": delivered_to_name,
                "cold_chain_handover_checked": cold_chain_handover_checked,
                "cod_collected_amount": cod_collected_amount,
                "proof_of_delivery_notes": proof_of_delivery_notes,
            },
            headers=self._headers(),
            timeout=self.timeout,
        )
        return self._handle_response(res)

    def regenerate_delivery_otp(self, delivery_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}/regenerate-otp"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reconcile_delivery_cod(self, delivery_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/deliveries/{delivery_id}/reconcile-cod"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ---- Procurement / Barcode / Cycle Counts / Purchase Returns ----
    def scan_barcode(self, barcode: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/medicines/scan-barcode"
        res = self._session().post(url, json={"barcode": barcode}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def generate_auto_po_drafts(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/auto-draft"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def submit_po_draft(self, po_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/{po_id}/submit"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_cycle_counts(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchase-orders/cycle-counts"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_cycle_count(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/cycle-counts"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def reconcile_cycle_count(self, cc_id: str, entries: List[Dict[str, Any]], auto_reconcile: bool = True) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchase-orders/cycle-counts/{cc_id}/reconcile"
        res = self._session().post(
            url, json={"entries": entries, "auto_reconcile": auto_reconcile}, headers=self._headers(), timeout=self.timeout
        )
        return self._handle_response(res)

    def list_purchase_returns(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchases/returns"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def create_purchase_return(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/purchases/returns"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_debit_notes(self, supplier_id: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/purchases/debit-notes"
        params = {"supplier_id": supplier_id} if supplier_id else {}
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ---- Financial Management: Udhar Khata, UTR Verification & Shift Z-Report ----
    def get_customer_credit_ledger(self, customer_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}/credit-ledger"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def record_customer_credit_payment(self, customer_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customers/{customer_id}/credit-payments"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_my_credit_ledger(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/credit-ledger"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def pay_my_credit_balance(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/credit-payments"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def verify_sale_payment(self, sale_id: str, payment_reference: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/sales/{sale_id}/verify-payment"
        res = self._session().post(
            url, json={"payment_reference": payment_reference}, headers=self._headers(), timeout=self.timeout
        )
        return self._handle_response(res)

    def preview_z_report(
        self, target_date: Optional[str] = None, opening_cash: float = 0.0, cash_expenses: Optional[float] = None, scope_to_cashier: bool = True
    ) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/z-reports/preview"
        params: Dict[str, Any] = {"opening_cash": opening_cash, "scope_to_cashier": scope_to_cashier}
        if target_date:
            params["target_date"] = target_date
        if cash_expenses is not None:
            params["cash_expenses"] = cash_expenses
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_z_reports(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/reports/z-reports"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def close_shift_z_report(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/z-reports/close"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def verify_z_report(self, report_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/reports/z-reports/{report_id}/verify"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ---- In-App Notification Centre ----
    def list_notifications(
        self, *, unread_only: bool = False, category: Optional[str] = None, sync: bool = False
    ) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/notifications"
        params: Dict[str, Any] = {"unread_only": unread_only, "sync": sync}
        if category:
            params["category"] = category
        res = self._session().get(url, params=params, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_unread_notification_count(self) -> int:
        url = f"{self.base_url}/api/v1/notifications/unread-count"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        data = self._handle_response(res)
        return int((data or {}).get("unread_count", 0))

    def sync_notifications(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/notifications/sync"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def mark_notification_read(self, notification_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/notifications/{notification_id}/read"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def mark_all_notifications_read(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/notifications/read-all"
        res = self._session().post(url, json={}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    # ---- Supplier OTIF Scorecard & Customer CSAT Feedback ----
    def get_supplier_scorecard(self, supplier_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/suppliers/{supplier_id}/scorecard"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_my_supplier_scorecard(self) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/supplier-portal/scorecard"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_my_feedback(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/customer-portal/feedback"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def submit_my_feedback(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/customer-portal/feedback"
        res = self._session().post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def list_tqm_feedback(self, escalated_only: bool = False) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/feedback"
        res = self._session().get(url, params={"escalated_only": escalated_only}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def respond_tqm_feedback(self, feedback_id: str, staff_response: str) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/feedback/{feedback_id}/respond"
        res = self._session().post(url, json={"staff_response": staff_response}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_tqm_report(self, period: str = "weekly") -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/reports"
        res = self._session().get(url, params={"period": period}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_tqm_spc(self, metric: str = "refund_rate", days: int = 14) -> Dict[str, Any]:
        url = f"{self.base_url}/api/v1/tqm/spc"
        res = self._session().get(url, params={"metric": metric, "days": days}, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)

    def get_policy_history(self, policy_id: str) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/api/v1/policies/{policy_id}/history"
        res = self._session().get(url, headers=self._headers(), timeout=self.timeout)
        return self._handle_response(res)


