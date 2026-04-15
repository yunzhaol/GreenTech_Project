# %%
import xlwings as xw

import pandas as pd
import numpy as np
from statistics import mean
from math import ceil


from num2words import num2words

import os


# %%
## INPUTS

QTY_KEY = ['Feet', 'Qty'] # Keywords for columns that represent quantity
OPTIONS_SHEET = "List"

wb = xw.Book.caller()

area_col = wb.names["AreaCol"].refers_to_range.value

script_dir = os.path.dirname(os.path.abspath(__file__))
price_path = os.path.normpath(os.path.join(script_dir, "..", "Price.xlsx"))

DOORS_ACCESSORIES = pd.read_excel(price_path, sheet_name="Rates_Master_Paint")
PAINT = pd.read_excel(price_path, sheet_name="Paint_Prices")

LABOR_WALL = {
    "Commercial": 0.45,
    "Standard": 0.58,
    "Special": 0.68
}

HR_SPEC_LABOR_VAL = 65

PAINT_ceiling_max = PAINT[PAINT['Application'].str.contains('Ceiling')]['Price_Sf'].max()
PAINT_ceiling_min = PAINT[PAINT['Application'].str.contains('Ceiling')]['Price_Sf'].min()
PAINT_ceiling_median = PAINT[PAINT['Application'].str.contains('Ceiling')]['Price_Sf'].median()

PAINT_finish_min = PAINT[PAINT['Application'].str.contains('Finish')]['Price_Sf'].min()
PAINT_finish_median = PAINT[PAINT['Application'].str.contains('Finish')]['Price_Sf'].median()

PAINT_primer_min = PAINT[PAINT['Application'].str.contains('Primer')]['Price_Sf'].min()
PAINT_primer_median = PAINT[PAINT['Application'].str.contains('Primer')]['Price_Sf'].median()
PAINT_primer_avg = PAINT[PAINT['Application'].str.contains('Primer')]['Price_Sf'].mean()

PAINT_val = {
    "Commercial": mean([PAINT_ceiling_min, PAINT_finish_min, PAINT_primer_min]),
    "Standard": mean([PAINT_ceiling_median, PAINT_finish_median, PAINT_primer_median]),
    "Special": mean([PAINT_ceiling_max, PAINT_finish_median, PAINT_primer_avg])
}


## Get basic info
display_name = wb.names["Name"].refers_to_range.value
email = wb.names["Email"].refers_to_range.value
phone = wb.names["Phone"].refers_to_range.value
date = wb.names["Date"].refers_to_range.value
date = date.strftime("%Y-%m-%d")
ref = wb.names["Quote"].refers_to_range.value

proj_typ = wb.names["ProjectType"].refers_to_range.value
tax = wb.names["Tax"].refers_to_range.value

# %%
def get_info(name):
    df_info = wb.names[name].refers_to_range.value

    df = pd.DataFrame(df_info[1:], columns=df_info[0])

    col_names_series = pd.Series(df.columns, index=df.columns)
    df.columns = df.iloc[0].fillna(col_names_series)
    df = df[1:]

    df.drop('Number', axis=1, inplace=True)
    df.dropna(how='all', inplace=True)

    df.Primer.fillna(0, inplace=True)
    df.Finish.fillna(0, inplace=True)

    df.columns = [col.replace("(Ft)", "").strip() for col in df.columns]

    # Append number to duplicate rooms
    is_duplicated = df.groupby(area_col)[area_col].transform('size') > 1

    cumulative_counts = df.groupby(area_col).cumcount() + 1

    df[area_col] = np.where(
        is_duplicated,
        df[area_col] + ' ' + cumulative_counts.astype(str),
        df[area_col]
    )

    return df

# %%
## Get and clean room, door and accesory data

walls = get_info("WallsInfo")
ceilings = get_info("CeilingInfo")
ceilings = ceilings[ceilings.Service=='Yes']
ceilings = ceilings.merge(walls[[area_col, 'Width', 'Depth']], how='left', on=area_col)


# %%
# Extras table
sheet = wb.names["Name"].refers_to_range.sheet

other_sheet = wb.sheets[OPTIONS_SHEET]

options = other_sheet.tables["Options"].range.options(pd.DataFrame, index=False, header=True).value
acc_options = [opt for opt in list(options.Accessories) if opt is not None]

columns = other_sheet.tables["Columns"].range.options(pd.DataFrame, index=False, header=True).value
door_columns = list(columns[columns.Type =="Door"].Option)
acc_columns = list(columns[columns.Type.isin(acc_options)].Option)
unpriced_columns = list(columns[columns.Type =="Unpriced"].Option)

extras = sheet.tables[0].range.options(pd.DataFrame, index=False, header=True).value
extras = extras.drop(columns="Number").set_index("Area")

doors = extras[[col for col in door_columns if col in extras.columns]].reset_index()
doors = doors.set_index('Area').dropna(how='all').reset_index()

accessories = extras[[col for col in acc_columns if col in extras.columns]].reset_index()
accessories = accessories.set_index('Area').dropna(how='all').reset_index()

unpaid = extras[[col for col in unpriced_columns if col in extras.columns]].reset_index()
unpaid = unpaid.set_index('Area').dropna(how='all').reset_index()



# %%
def calc(df, type):
    calcs = df.merge(PAINT[['Description', 'Price_Customer', 'Coverage_Sf']], how='left', left_on='Primer Material', right_on='Description')
    calcs = calcs.rename(columns={'Price_Customer': 'PrimingPriceGal', 'Coverage_Sf':'PrimingCoverage'})
    calcs.drop('Description', axis=1, inplace=True)

    calcs = calcs.merge(PAINT[['Description', 'Price_Customer', 'Coverage_Sf']], how='left', left_on='Finish Material', right_on='Description')
    calcs = calcs.rename(columns={'Price_Customer': 'FinishPriceGal', 'Coverage_Sf':'FinishCoverage'})
    calcs.drop('Description', axis=1, inplace=True)

    calcs['HR Labor'] = 0

    if type=="Walls":
        area_sf = 2*calcs.Width*calcs.Height  + 2*calcs.Depth*calcs.Height 
    else:
        area_sf = calcs.Width*calcs.Depth


    primer_area = calcs.Primer * area_sf
    finish_area = calcs.Finish * area_sf

    calcs['TotArea'] =  primer_area + finish_area

    calcs['Init'] = LABOR_WALL[proj_typ] * calcs.TotArea + PAINT_val[proj_typ]*calcs.TotArea

    calcs['PrimerGal'] = primer_area/calcs.PrimingCoverage  

    calcs['FinishGal'] = finish_area/calcs.FinishCoverage  


    return calcs


def door_calc(df):
    prices = DOORS_ACCESSORIES[DOORS_ACCESSORIES.Category.str.lower()=='door'][['Item Name', 'Value Per Unit']]

    calcs = df.merge(prices, how='left', left_on="Door_Type", right_on='Item Name')
    calcs.drop('Item Name', axis=1, inplace=True)

    calcs['Price'] = calcs.Door_Qty * calcs.Door_Coat * calcs['Value Per Unit']

    return calcs
    
def acc_calc(df):
    prices = DOORS_ACCESSORIES[DOORS_ACCESSORIES.Category.str.lower()=='accessory'][['Item Name', 'Value Per Unit']]

    calcs = {}

    cols = ['Area']
    for option in acc_options:
        option_cols = [col for col in df if option in col]
        qty_name = [col for col in option_cols if 'Feet' in col][0]
        coat_name = [col for col in option_cols if 'Coat' in col][0]

        new_df = df[cols + option_cols]

        price_unit = prices[prices['Item Name'].str.lower() == option.lower()]['Value Per Unit'].values[0]

        new_name = f"{option}Price"

        new_df[new_name] = new_df[qty_name]*new_df[coat_name]*price_unit
        
        calcs[option] = {'Coats': coat_name, 'Df': new_df}

    return calcs

def get_supplies(df):
    supplies = {}

    for _, row in df.iterrows():
        primer = row['Primer Material']
        finish = row['Finish Material']
        if primer is not None:
            gal = row['PrimerGal']
            if primer in supplies:
                supplies[primer]['Unrounded'] += gal
            else:
                supplies[primer] = {'Unrounded': gal}
        if finish is not None:
            gal = row['FinishGal']
            if finish in supplies:
                supplies[finish]['Unrounded'] += gal
            else:
                supplies[finish] = {'Unrounded': gal}

        
    for mat in supplies:
        gal = ceil(supplies[mat]['Unrounded'])
        price_gal = PAINT[PAINT.Description== mat].Price_Customer.values[0]

        supplies[mat]['Rounded'] = gal
        supplies[mat]['Price'] = price_gal*gal

    return supplies

def calc_supplies(df, sup):
    for i, row in df.iterrows():
        primer_mat = row['Primer Material']
        finish_mat = row['Finish Material']

        price = 0
        
        if primer_mat is not None:
            primer_full = sup[primer_mat]['Unrounded']
            primer_gal = row['PrimerGal']
            ratio = primer_gal/primer_full
            
            price+= ratio * sup[primer_mat]['Price']

        if finish_mat is not None:
            finish_full = sup[finish_mat]['Unrounded']
            finish_gal = row['FinishGal']
            ratio = finish_gal/finish_full
            
            price +=  ratio * sup[finish_mat]['Price']

        df.loc[i, 'Supplies'] = price
    
    return df


def write(defined_name, val):
    wb.names[defined_name].refers_to_range.value = val
    wb.save()

# %%

def full_run():


    wall_calcs = calc(walls, "Walls")
    ceiling_calcs = calc(ceilings, "Ceiling")

    door_calcs = door_calc(doors)
    acc_calcs = acc_calc(accessories)


    supplies = get_supplies(wall_calcs)
    wall_calcs = calc_supplies(wall_calcs, supplies)

    # %%
    ## Create json file for api

    items = []
    init_price = 0
    final_price = 0


    for room in wall_calcs[area_col]:
        string = f"{room.upper()}\n" 

        total_price = 0

        ## Walls 
        primer_coats = wall_calcs[wall_calcs[area_col]==room]['Primer'].values[0]
        finish_coats = wall_calcs[wall_calcs[area_col]==room]['Finish'].values[0]

        primer_finish = ""
        primer_finish += f"Priming ({num2words(primer_coats)} {'coat' if primer_coats==1 else 'coats'}) " if primer_coats > 0 else ""
        primer_finish += ", " if primer_coats > 0 and finish_coats > 0 else ""
        primer_finish += f"Finish ({num2words(finish_coats)} {'coat' if primer_coats==1 else 'coats'})" if finish_coats > 0 else ""

        price = wall_calcs[wall_calcs[area_col]==room]['Init'].values[0]
        total_price += price

        init_price += price
        final_price += price

        string += f"- Walls: {primer_finish} ${round(price, 2):.2f}\n"


        ## Ceilings
        if room in ceiling_calcs[area_col].values:
            priming_coats = ceiling_calcs[ceiling_calcs[area_col]==room]['Primer'].values[0]
            finish_coats = ceiling_calcs[ceiling_calcs[area_col]==room]['Finish'].values[0]

            primer_finish = ""
            primer_finish += f"Priming ({num2words(priming_coats)} {'coat' if priming_coats==1 else 'coats'})" if priming_coats > 0 else ""
            primer_finish += ", " if priming_coats > 0 and finish_coats > 0 else ""
            primer_finish += f"Finish ({num2words(finish_coats)} {'coat' if priming_coats==1 else 'coats'})" if finish_coats > 0 else ""

            price = ceiling_calcs[ceiling_calcs[area_col]==room]['Init'].values[0]
            total_price += price

            init_price += price
            final_price += price

            ceiling_string = f"- Ceiling: {primer_finish} ${round(price, 2):.2f}\n"
        else:
            ceiling_string = "- Ceiling: Excluded\n"

        string += ceiling_string

        ## Doors
        qty = int(door_calcs[door_calcs.Area==room]['Door_Qty'].values[0])
        coats = door_calcs[door_calcs.Area==room]['Door_Coat'].values[0]
        type = door_calcs[door_calcs.Area==room]['Door_Type'].values[0]

        price = door_calcs[door_calcs.Area==room]['Price'].values[0]
        total_price += price

        final_price += price

        string += f"- Doors: {type}" 
        string += f" (x{qty})" if qty>1 else ""
        string += f" ({num2words(coats)} {'coat' if coats==1 else 'coats'})"
        string += f" ${round(price, 2):.2f}\n"
        

        ## Accessories
        for acc in acc_calcs:
            df = acc_calcs[acc]['Df']
            coat_name = acc_calcs[acc]['Coats']

            if room in df.Area.values:
                coats = int(df[df.Area == room][[coat_name]].values[0][0])
                price = df[df.Area == room][[col for col in df.columns if 'Price' in col]].values[0][0]

                total_price += price
                final_price += price

                string += f"- {acc} ({num2words(coats)} {'coat' if coats==1 else 'coats'}): ${round(price, 2):.2f}\n"
            else:
                string += f"- {acc}: Excluded\n"


        ## Unpriced
        if room in unpaid.Area.values:
            item = unpaid[unpaid.Area == room]['Item'].values[0]
            price = unpaid[unpaid.Area == room]['Price'].values[0]

            total_price += price
            final_price += price

            string += f"- {item}: ${round(price, 2):.2f}\n"


        ## Supplies
        price = wall_calcs[wall_calcs[area_col]==room]['Supplies'].values[0]
        total_price += price
        final_price += price
        
        string += f"- Supplies: ${round(price, 2):.2f}"


        items.append({'description': string, 'qty': 1, "unit_price": round(total_price,2)})




    # %%
    ## Write json file

    js = {
        "customer": {
            "display_name": display_name,
            "email": email,
            "phone": phone
        },
        "quote":{
            "reference": ref,
            "date": date
        },
        "items": items,
        "currency": "CAD"
    }

    # %%
    # Write values to worksheet

    total_area = sum(wall_calcs.TotArea) + sum(ceiling_calcs.TotArea)

    write("TotArea", total_area)
    write("InitEst", round(init_price, 2))
    write("GranTotal", round(final_price, 2))


    return js




