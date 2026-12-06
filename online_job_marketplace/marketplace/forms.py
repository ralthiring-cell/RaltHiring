from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Requisition, JobPosting, Application, UserProfile

class RequisitionForm(forms.ModelForm):
    class Meta:
        model = Requisition
        fields = ["title", "department", "headcount", "budget_min", "budget_max", "description", "required_skills"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

class JobPostingForm(forms.ModelForm):
    class Meta:
        model = JobPosting
        fields = ["title", "company", "location", "employment_type", "salary_min", "salary_max", "description", "required_skills", "external_url"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["resume_text", "cover_letter"]
        widgets = {"resume_text": forms.Textarea(attrs={"rows": 5}), "cover_letter": forms.Textarea(attrs={"rows": 4})}

class ProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ["skills", "resume_text", "organization"]
