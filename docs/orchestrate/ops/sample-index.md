# Örnek kapsam tablosu (37 çalışılmış örnek)

Kaynak: `dataset/sample_marketing_requests.csv` + `dataset/sample_output.csv` (commit 44cc3a7, public starter repo). Toplam: 37 vaka. Ayrıntılı tablo: `sample-index.csv`.

## Dağılım

### Hedef türü
| Değer | Adet |
|---|---|
| cost_per_outcome | 34 |
| max_confirmed_outcomes | 1 |
| net_value | 2 |

### İkincil metrik
| Değer | Adet |
|---|---|
| ai_factory_guide_delivery_success_rate | 1 |
| air_monarch_return_rate | 1 |
| coastal_collection_return_rate | 1 |
| compatible_case_return_rate | 1 |
| dealer_no_show_rate | 2 |
| featured_bar_substitution_rate | 1 |
| first_delivery_failure_rate | 1 |
| first_order_delivery_failure_rate | 1 |
| first_session_eligibility_rejection_rate | 1 |
| fold8_switcher_return_rate | 1 |
| gift_claim_rejection_rate | 1 |
| guide_delivery_failure_rate | 1 |
| kit_request_rejection_rate | 1 |
| late_gift_fulfillment_rate | 1 |
| multipack_stock_cancellation_rate | 1 |
| paid_pickup_cancellation_rate | 2 |
| parlour_code_rejection_rate | 1 |
| playset_return_rate | 1 |
| port_completion_failure_rate | 1 |
| published_workflow_verification_rate | 1 |
| qualified_demo_no_show_rate | 1 |
| sandbox_publish_verification_rate | 1 |
| seven_day_uninstall_rate | 4 |
| soundgear_clips_return_rate | 1 |
| starter_review_test_failure_rate | 1 |
| substitution_rate | 1 |
| test_checkout_misrouting_rate | 1 |
| trade_in_estimate_disqualification_rate | 1 |
| two_channel_publish_success_rate | 1 |
| workflow_verification_failure_rate | 3 |

### Operatör
| Değer | Adet |
|---|---|
| <= | 33 |
| >= | 4 |

### A/B analiz edildi mi (örnek çıktısı)
| Değer | Adet |
|---|---|
| no | 35 |
| yes | 2 |

### A/B önerildi mi (örnek çıktısı)
| Değer | Adet |
|---|---|
| no | 30 |
| yes | 7 |

### Medya kanıtı var mı
| Değer | Adet |
|---|---|
| no | 24 |
| yes | 13 |

### Örnek çıktısı var mı
| Değer | Adet |
|---|---|
| yes | 37 |

## Vaka listesi

| case | kampanya | hedef | ikincil metrik | op | A/B analiz | A/B öneri | medya |
|---|---|---|---|---|---|---|---|
| case_01 | campaign_03 | cost_per_outcome | seven_day_uninstall_rate | <= | yes | yes | yes |
| case_02 | campaign_01 | cost_per_outcome | kit_request_rejection_rate | <= | no | no | no |
| case_03 | campaign_02 | max_confirmed_outcomes | late_gift_fulfillment_rate | <= | no | no | yes |
| case_04 | campaign_03 | cost_per_outcome | seven_day_uninstall_rate | <= | no | no | no |
| case_05 | campaign_04 | cost_per_outcome | gift_claim_rejection_rate | <= | no | no | no |
| case_06 | campaign_05 | cost_per_outcome | guide_delivery_failure_rate | <= | no | no | no |
| case_07 | campaign_06 | cost_per_outcome | port_completion_failure_rate | <= | no | no | no |
| case_08 | campaign_07 | cost_per_outcome | compatible_case_return_rate | <= | no | no | no |
| case_09 | campaign_08 | cost_per_outcome | trade_in_estimate_disqualification_rate | <= | no | no | no |
| case_10 | campaign_09 | cost_per_outcome | fold8_switcher_return_rate | <= | no | no | yes |
| case_11 | campaign_10 | cost_per_outcome | ai_factory_guide_delivery_success_rate | >= | no | no | no |
| case_12 | campaign_11 | net_value | playset_return_rate | <= | no | no | no |
| case_13 | campaign_12 | cost_per_outcome | qualified_demo_no_show_rate | <= | no | no | yes |
| case_14 | campaign_13 | cost_per_outcome | two_channel_publish_success_rate | >= | no | no | no |
| case_15 | campaign_14 | cost_per_outcome | first_session_eligibility_rejection_rate | <= | no | no | no |
| case_16 | campaign_15 | cost_per_outcome | multipack_stock_cancellation_rate | <= | no | no | no |
| case_17 | campaign_16 | cost_per_outcome | parlour_code_rejection_rate | <= | no | no | yes |
| case_18 | campaign_17 | cost_per_outcome | dealer_no_show_rate | <= | no | no | yes |
| case_19 | campaign_18 | cost_per_outcome | substitution_rate | <= | no | no | no |
| case_20 | campaign_19 | cost_per_outcome | first_delivery_failure_rate | <= | no | no | yes |
| case_21 | campaign_20 | cost_per_outcome | air_monarch_return_rate | <= | no | no | no |
| case_22 | campaign_21 | cost_per_outcome | seven_day_uninstall_rate | <= | no | no | no |
| case_23 | campaign_22 | cost_per_outcome | paid_pickup_cancellation_rate | <= | no | no | no |
| case_24 | campaign_23 | cost_per_outcome | test_checkout_misrouting_rate | <= | no | no | no |
| case_25 | campaign_24 | cost_per_outcome | published_workflow_verification_rate | >= | no | no | no |
| case_26 | campaign_25 | cost_per_outcome | soundgear_clips_return_rate | <= | no | no | no |
| case_27 | campaign_26 | net_value | coastal_collection_return_rate | <= | no | no | no |
| case_28 | campaign_27 | cost_per_outcome | featured_bar_substitution_rate | <= | no | no | no |
| case_29 | campaign_28 | cost_per_outcome | sandbox_publish_verification_rate | >= | no | no | no |
| case_30 | campaign_29 | cost_per_outcome | starter_review_test_failure_rate | <= | no | yes | yes |
| case_31 | campaign_30 | cost_per_outcome | workflow_verification_failure_rate | <= | no | no | no |
| case_32 | campaign_22 | cost_per_outcome | paid_pickup_cancellation_rate | <= | yes | yes | yes |
| case_33 | campaign_19 | cost_per_outcome | first_order_delivery_failure_rate | <= | no | yes | yes |
| case_34 | campaign_03 | cost_per_outcome | seven_day_uninstall_rate | <= | no | yes | yes |
| case_35 | campaign_17 | cost_per_outcome | dealer_no_show_rate | <= | no | no | no |
| case_636 | campaign_30 | cost_per_outcome | workflow_verification_failure_rate | <= | no | yes | yes |
| case_637 | campaign_30 | cost_per_outcome | workflow_verification_failure_rate | <= | no | yes | yes |
