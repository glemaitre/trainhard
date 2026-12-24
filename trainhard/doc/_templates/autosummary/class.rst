{# Numpydoc renders class Attributes with their descriptions through autoclass. #}
{{ fullname | escape | underline }}

.. currentmodule:: {{ module }}

.. autoclass:: {{ objname }}
   {% set public_methods = methods | reject("equalto", "__init__") | list %}
   {% if public_methods %}
   .. rubric:: {{ _('Methods') }}

   .. autosummary::
   {% for item in public_methods %}
      ~{{ name }}.{{ item }}
   {% endfor %}
   {% endif %}

.. minigallery:: {{ fullname }}
   :add-heading:
