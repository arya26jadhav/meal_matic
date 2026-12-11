"""
EDI machine-learning package.

Two models, both trained on the data schools already submit through the portal:

  * Attendance prediction  - how many students will be present on a future day
  * Wastage prediction     - how much food will be wasted, and how many meals
                             should be prepared to keep that waste low

Public entry points live in ml.service (used by ml_prediction.py) and
ml.train (command-line retraining).
"""
