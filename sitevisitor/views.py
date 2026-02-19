from django.shortcuts import render,redirect,get_object_or_404
from django.http import HttpResponse
from django.contrib.auth.models import User
from django.contrib import messages
from adminpanel import models
from django.core.mail import send_mail
from django.conf import settings
from sitevisitor.models import UserProfile
from adminpanel.models import Event,Attendee,Registration,Ticket
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
import razorpay
from django.db import transaction

# Create your views here.


# Initialize Razorpay client
client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def home(request):
    return render(request,'sitevisitor/home.html')


def profile_view(request):
    profile,created = UserProfile.objects.get_or_create(user=request.user)
    return render(request,'sitevisitor/profile.html',{'profile':profile})

def reset_password(request):
    return render(request,'reset_password.html')

def loginn(request):
    if request.method == "POST":
        username = request.POST.get('username','')
        password = request.POST.get('password','')
        
        user = authenticate(request,username=username,password=password)
        
        if user is not None:
            if user.is_staff:
                login(request,user)
                messages.success(request,"Login successfully")
                return redirect('adminpanel:dashboard')
            else:
                login(request,user)
                messages.success(request,'Login successfully') 
                return redirect('sitevisitor:home')
        else:
            messages.error(request,'Invalid username or password.Try again!')
        return redirect('sitevisitor:login')
    
    return render(request, 'sitevisitor/login.html') 

def register(request):
        if request.method == "POST":
            username = request.POST.get('username')
            firstname = request.POST.get('firstname')
            lastname = request.POST.get('lastname')
            email = request.POST.get('email')
            password1 = request.POST.get('password1')
            password2 = request.POST.get('password2')
            
            if User.objects.filter(username=username).exists():
                messages.error(request, 'Username already taken. Please choose another one!!!')
                return redirect('sitevisitor:register') 
        
            if password1 != password2:
                messages.error(request,"Password doesn't match , Try again!!!")
                return redirect('sitevisitor:register')
            else:
                my_user=User.objects.create_user(username=username,
                                                first_name=firstname,
                                                last_name=lastname,
                                                email=email,
                                                password=password1)
                my_user.save() 
            messages.success(request,"User created successfully")
            return redirect('sitevisitor:login')   
            
        return render(request,'sitevisitor/signup.html')

@login_required(login_url='/login/')
def event_list(request):
      events = Event.objects.all()
      return render(request,'sitevisitor/event_list.html',{'events':events})

@login_required(login_url='/login/')
def event_details(request,event_id):
    event = get_object_or_404(Event,id=event_id)
    is_sold_out = event.capacity <= 0 
    return render(request,'sitevisitor/event_detail.html',{'event':event,"is_sold_out": is_sold_out})

@login_required(login_url='/login/')
def event_booking(request, event_id):
    event = get_object_or_404(Event, id=event_id)

    if request.user.is_superuser:
        messages.error(request, "Super admins are not allowed to book events.")
        return redirect("sitevisitor:event_list")

    attendee, created = Attendee.objects.get_or_create(
        user=request.user,
        defaults={'name': request.user.username, 'email': request.user.email}
    )

    if request.method == "POST":
        ticket_quantity = int(request.POST.get("ticket_quantity", 1))
        ticket_type = request.POST.get("ticket_type", "Regular")

        if ticket_quantity > event.capacity:
            messages.error(request, "Not enough tickets available!")
            return redirect("sitevisitor:event_booking", event_id=event.id)

        price = event.vip_price if ticket_type == "VIP" else event.ticket_price
        price = float(price)
        amount = int(price * ticket_quantity * 100)

        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

        razorpay_order = client.order.create({
            'amount': amount,
            'currency': 'INR',
            'payment_capture': '1'
        })

        # Save booking info in session (TEMP)
        request.session['ticket_data'] = {
            'event_id': event.id,
            'attendee_id': attendee.id,
            'ticket_type': ticket_type,
            'ticket_quantity': ticket_quantity,
            'price': price,
        }

        context = {
            'order_id': razorpay_order['id'],
            'amount': amount,
            'key_id': settings.RAZORPAY_KEY_ID,
            'event': event,
            'ticket_type': ticket_type,
            'ticket_quantity': ticket_quantity,
            'price': price,
            'total_amount': price * ticket_quantity,
        }
        return render(request, "sitevisitor/payment.html", context)

    return render(request, "sitevisitor/event_booking.html", {"event": event})



@csrf_exempt
def payment_success(request):
    if request.method == "POST":
        payment_id = request.POST.get("razorpay_payment_id")
        order_id = request.POST.get("razorpay_order_id")
        signature = request.POST.get("razorpay_signature")

        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        client.utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })

        # Get session data
        ticket_data = request.session.get("ticket_data")
        if not ticket_data:
            return HttpResponse("Session expired")

        event = Event.objects.get(id=ticket_data["event_id"])
        attendee = Attendee.objects.get(id=ticket_data["attendee_id"])

        # Recalculate price (security)
        if ticket_data["ticket_type"] == "VIP":
            price = event.vip_price
        else:
            price = event.ticket_price

        # Create ticket AFTER payment
        ticket = Ticket.objects.create(
            event=event,
            attendee=attendee,
            ticket_type=ticket_data["ticket_type"],
            ticket_quantity=ticket_data["ticket_quantity"],
            price=price
        )

        # Reduce capacity
        event.capacity -= ticket.ticket_quantity
        event.save()

        # Clear session
        del request.session["ticket_data"]

        return render(request, "sitevisitor/payment_success.html", {"ticket": ticket})


@login_required(login_url='/login/')
def logout_view(request):
    logout(request)
    messages.success(request,'You were logged out!!!')
    return redirect('sitevisitor:home')

def about(request):
    return render(request,'sitevisitor/about.html')