from __future__ import annotations
import math
import pandas as pd

def fmt(value, digits=2):
    if value is None: return 'не рассчитывается'
    if isinstance(value, float) and math.isnan(value): return 'не достигается'
    if isinstance(value, float) and math.isinf(value): return 'неограниченно'
    return f"{value:,.{digits}f}".replace(',', ' ').replace('.', ',')

def discount_factor(config, year):
    return 1 / ((1 + config['discount_rate_annual']) ** year)

def api_request_price(config, year, price_factor=1.0):
    a=config['api_model']; p=config['request_profile']
    growth=(1+a['annual_price_growth']) ** (year-1)
    return ((p['input_tokens']/1000)*a['input_price_per_1k_tokens'] + (p['output_tokens']/1000)*a['output_price_per_1k_tokens']) * growth * price_factor

def api_rows(config, volume_factor=1.0, price_factor=1.0):
    a=config['api_model']; rows=[]
    for year,base_volume in enumerate(config['monthly_request_volumes'],1):
        volume=base_volume*config['months_per_year']*volume_factor
        price=api_request_price(config,year,price_factor)
        token_cost=volume*price
        integration=a['integration_cost'] if year==1 else 0
        total=token_cost+integration
        rows.append({'year':year,'requests':volume,'price_per_request':price,'api_variable_cost':token_cost,'integration_cost':integration,'total_cost':total,'discounted_cost':total*discount_factor(config,year)})
    return pd.DataFrame(rows)

def self_host_rows(config):
    s=config['self_host_model']; rows=[]
    for year in range(1,config['analysis_horizon_years']+1):
        equipment=s['equipment_cost'] if year==1 else 0
        fine=s['fine_tuning_cost'] if year==1 else 0
        integration=s['integration_cost'] if year==1 else 0
        annual=s['annual_operation_cost']+s['annual_devops_cost']+s['annual_electricity_cooling_cost']
        total=equipment+fine+integration+annual
        rows.append({'year':year,'requests':config['monthly_request_volumes'][year-1]*config['months_per_year'],'equipment_cost':equipment,'fine_tuning_cost':fine,'integration_cost':integration,'annual_opex':annual,'total_cost':total,'discounted_cost':total*discount_factor(config,year)})
    return pd.DataFrame(rows)

def hybrid_rows(config, volume_factor=1.0, price_factor=1.0):
    h=config['hybrid_model']; rows=[]
    for year,base_volume in enumerate(config['monthly_request_volumes'],1):
        volume=base_volume*config['months_per_year']*volume_factor
        paid=volume*h['paid_share']
        price=api_request_price(config,year,price_factor)
        api_cost=paid*price
        integration=h.get('integration_cost',0) if year==1 else 0
        cache=h['annual_cache_cost']
        total=api_cost+cache+integration
        rows.append({'year':year,'requests':volume,'paid_requests':paid,'effective_price_per_request':price*h['paid_share'],'api_variable_cost':api_cost,'cache_cost':cache,'integration_cost':integration,'total_cost':total,'discounted_cost':total*discount_factor(config,year)})
    return pd.DataFrame(rows)

def summary(df):
    return {'tco':float(df['total_cost'].sum()),'npv_cost':float(df['discounted_cost'].sum()),'yearly_costs':df['total_cost'].tolist()}

def model_summaries(config, volume_factor=1.0, price_factor=1.0):
    return {'api':summary(api_rows(config,volume_factor,price_factor)),'self_host':summary(self_host_rows(config)),'hybrid':summary(hybrid_rows(config,volume_factor,price_factor))}

def break_even_api_self_host(config, discounted=True):
    base_api=api_rows(config,0,1)
    variable_api=api_rows(config,1,1)
    self_df=self_host_rows(config)
    fixed_api=base_api['discounted_cost'].sum() if discounted else base_api['total_cost'].sum()
    self_cost=self_df['discounted_cost'].sum() if discounted else self_df['total_cost'].sum()
    variable_cost=(variable_api['discounted_cost'].sum()-fixed_api) if discounted else (variable_api['total_cost'].sum()-fixed_api)
    total_requests=sum(config['monthly_request_volumes'])*config['months_per_year']
    if variable_cost<=0: return None
    scale=(self_cost-fixed_api)/variable_cost
    return {'scale_factor':float(scale),'requests_total':float(scale*total_requests),'fixed_api_cost':float(fixed_api),'self_host_cost':float(self_cost),'variable_api_cost_at_base_volume':float(variable_cost)}

def recommendation(summary_table, config):
    best=summary_table.loc[summary_table['NPV затрат'].idxmin()]
    return f"Наименьшие дисконтированные затраты имеет вариант «{best['Вариант']}» ({fmt(best['NPV затрат'])} {config['currency']})."
