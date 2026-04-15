import calculations
import create_estimate as est
import webbrowser
import tempfile
import json
import pathlib

import xlwings as xw




def main():

    app = xw.apps.active
    
    app.status_bar = "Running calculations..."
    quote_data = calculations.full_run()
    
    
    app.status_bar = "Creating estimate..."
    

    result = est.vba_main(quote_data)
    
    
    if not result.get("ok"):
        message = result['error']
        title = "Error"
    else:
#        message = f"Created estimate quote for {returned["customer_name"]} located in {returned["pdf_path"]}"
        message = f"""
            Created estimate for {result.get('customer_name')}: \n
            Reference: {result.get('reference')} \n
            Status: {result.get('status')} \n
            PDF: {result.get('pdf_path')} \n
            QuickBooks Estimate ID: {result.get('estimate_id')}
        """
        title = "Complete"

    app.alert(message, title, buttons="ok")
    
    if result.get("ok"):
        app.status_bar = "Opening estimate..."
        webbrowser.open_new(f'file://{result["pdf_path"]}')
    



if __name__ == "__main__":
    main()




